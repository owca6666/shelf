"""Polish editions: volumes, ISBNs, prices and dates.

Two public sources are combined:
  * data.bn.org.pl  - National Library of Poland catalogue. Says manga or novel and gives cover prices.
  * e-isbn.pl       - Poland's ISBN registry. Exact dates, and books the library does not list yet.
The registry's search by title is for people using its website and refuses programs. Its public API can list all the
ISBNs of one publisher, so Shelf keeps the lists of the publishers it needs and looks for titles in them.
"""
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import db, domain, providers
from .wiki import fold

MONTHS = {m: i for i, m in enumerate(
    "styczen luty marzec kwiecien maj czerwiec lipiec sierpien wrzesien pazdziernik listopad grudzien".split(), 1)}
SPECIAL = re.compile(r"twarda|specjaln|limitowan|kolekcjonersk|zintegrowan", re.I)
DIGITAL = re.compile(r"pdf|epub|mobi|e-?book|online|elektron", re.I)
NOVEL_TAG = re.compile(r"\(\s*(LN|light novel|powie[sś][cć])\s*\)|\blight novel\b", re.I)
LN_PUBLISHERS = re.compile(r"\b(kotori|waneko|studio jg|fantastica|dango|yumegari|mangarden)\b")
ONIX = "{http://ns.editeur.org/onix/3.0/reference}"
BATCH, PAUSE, MOST = 4, 0.5, 150  # the registry: books asked about at once, seconds before each batch, books per search
API = "https://e-isbn.pl/IsbnWeb/api.xml?"
FULL_READ = 30  # days between full reads of a publisher's list; in between only changes are asked for
_reading = threading.Lock()


def number_of(text: str) -> int | None:
    m = re.search(r"\d{1,4}(?:[.,]\d)?(?!\d)", text or "")
    return int(domain.Decimal(m[0].replace(",", ".")) * 1000) if m else None


def tidy(title: str) -> str:
    """'Atak tytanow = Shingeki no Kyojin.' -> 'Atak tytanow'"""
    title = NOVEL_TAG.sub("", title.split("=")[0])
    title = re.sub(r"\b(edycja|wydanie) (specjaln|limitowan|kolekcjonersk)\w*", "", title, flags=re.I)
    return re.sub(r"\s+", " ", title).strip(" .,:;/-–")


def polish_isbn(text: str) -> str | None:
    s = domain.clean_isbn(text)
    if domain.valid10(s):
        s = domain.to13(s)
    return s if domain.valid13(s) and s.startswith("97883") else None


def _price(text: str) -> int | None:
    """'zł 29,99 : 32,99 : 34,99' lists each printing; the last is the current cover price."""
    found = re.findall(r"\d{1,4}(?:[.,]\d{2})?(?!\d)", text or "")
    return int(domain.Decimal(found[-1].replace(",", ".")) * 100) if found else None


# --- National Library ----------------------------------------------------
def read_bib(bib: dict) -> dict | None:
    """One catalogue record of a printed Polish book, or None.

    -> {name, head, media, number (None for a single book), isbn13, rrp, month, year, special, author, authors, publisher}
    """
    fields: dict[str, list[list[tuple[str, str]]]] = {}
    for f in (bib.get("marc") or {}).get("fields", []):
        for tag, body in f.items():
            if isinstance(body, dict):
                fields.setdefault(tag, []).append([(k, str(v)) for s in body.get("subfields", []) for k, v in s.items()])
    title = (fields.get("245") or [[]])[0]
    parts = [v for k, v in title if k == "n"]
    number = number_of(parts[-1]) if parts else None
    if not str(bib.get("language", "")).startswith("polski") or bib.get("kind", "książka") != "książka":
        return None

    kinds = fold(f"{bib.get('genre', '')} {bib.get('formOfWork', '')}")
    if re.search(r"manga|manhwa|manhua|komiks|comics|graficzna", kinds):
        media = "manga"
    elif LN_PUBLISHERS.search(fold(bib.get("publisher", ""))) or "light novel" in fold(" ".join(v for _, v in title)):
        media = "light_novel"  # these houses publish only Japanese and Korean fiction
    else:
        media = "other"

    best = None
    for sub in fields.get("020", []):
        note = " ".join(v for k, v in sub if k == "q")
        code = next((v for k, v in sub if k == "a"), None)
        if not code and "ponownie nadany" in note:  # same ISBN reused for a reprint
            code = next((v for k, v in sub if k == "z"), None)
        isbn = polish_isbn(code or "")
        if not isbn or DIGITAL.search(note) or re.search(r"seria|ca[lł]o[sś][cć]", note, re.I):
            continue
        row = {"isbn13": isbn, "special": bool(SPECIAL.search(note)),
               "rrp": _price(" ".join(v for k, v in sub if k == "c"))}
        if best is None or (best["special"] and not row["special"]):
            best = row
    if not best:
        return None

    head = tidy(next((v for k, v in title if k == "a"), ""))
    rest = " ".join(v for k, v in title if k == "b")
    # An earlier $n, as in "Ksiega 2, 4", belongs to the name.
    main = " ".join([next((v for k, v in title if k == "a"), ""), rest]).split("=")[0]  # after '=' is the original title
    name = tidy(" ".join([main, *parts[:-1]]))
    printed = " ".join(v for tag in ("260", "264") for sub in fields.get(tag, []) for k, v in sub if k == "c")
    m = re.search(r"([^\W\d]+)\s+(\d{4})", printed)
    month = (int(m[2]), MONTHS[fold(m[1])]) if m and fold(m[1]) in MONTHS else None
    years = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", printed) or [str(bib.get("publicationYear") or "")[:4]]
    year = int(years[-1]) if years[-1].isdigit() else None
    if (year or 0) < 2010:
        best["rrp"] = None  # out of print, and before 1995 in old zloty

    people = [([v for k, v in sub if k == "a"], " ".join(v for k, v in sub if k == "e"), tag)
              for tag in ("100", "700") for sub in fields.get(tag, [])]
    authors = [readable(a[0]) for a, role, tag in people if a and (
        re.search(r"autor|tekst|scenariusz|ilustr|rysun", role, re.I) or (tag == "100" and not role))]
    writer = next((readable(a[0]) for a, _, tag in people if a and tag == "100"), authors[0] if authors else "")
    house = next((v for tag in ("260", "264") for sub in fields.get(tag, []) for k, v in sub if k == "b"), "")
    return {**best, "name": name, "head": head, "media": media, "number": number, "month": month, "year": year,
            "author": writer, "authors": authors, "publisher": tidy(house).strip('"')}


def readable(name: str) -> str:
    """'King, Stephen.' -> 'Stephen King'"""
    last, _, first = name.strip(" .,").partition(",")
    return f"{first.strip()} {last}".strip()


def bibs(pages: int = 6, **query) -> list[dict]:
    """Catalogue records matching a query, read a hundred at a time."""
    url, out = "https://data.bn.org.pl/api/institutions/bibs.json?" + urllib.parse.urlencode({"limit": 100, **query}), []
    for _ in range(pages):
        data = providers.http_json(url)
        got = data.get("bibs") or []
        out += [r for r in map(read_bib, got) if r]
        url = data.get("nextPage") or ""
        if len(got) < 100 or not url.startswith("https://data.bn.org.pl/"):
            break
    return out


def catalogue(title: str) -> list[dict]:
    return [r for r in bibs(title=title) if r["number"] is not None]


# --- ISBN registry --------------------------------------------------------
def read_onix(text: str) -> dict | None:
    product = ET.fromstring(text).find(f"{ONIX}Product")
    return None if product is None else read_product(product)


def read_product(product) -> dict | None:
    form = product.findtext(f".//{ONIX}ProductForm") or ""
    if form[:1] in ("E", "D", "A"):  # e-books and audio
        return None
    title = product.findtext(f".//{ONIX}TitleElement/{ONIX}TitleText") or ""
    when = None
    for d in product.iter(f"{ONIX}PublishingDate"):
        raw = d.findtext(f"{ONIX}Date") or ""
        # 30 December is what the registry shows when only the year is known.
        if d.findtext(f"{ONIX}PublishingDateRole") == "01" and re.fullmatch(r"\d{8}", raw) and not raw.endswith("1230"):
            try:
                when = date(int(raw[:4]), int(raw[4:6]), int(raw[6:])).isoformat()
            except ValueError:
                pass
    isbn = next((v for v in (polish_isbn(e.text) for e in product.iter(f"{ONIX}IDValue")) if v), None)
    if not isbn:
        return None
    name, number = tidy(title), number_of(product.findtext(f".//{ONIX}PartNumber") or "")
    if number is None and (m := re.match(r"(.+?)[\s,.:]+tom\s+(\d{1,3})$", name, re.I)):  # "One-Punch Man tom 33"
        name, number = tidy(m[1]), int(m[2]) * 1000
    return {"isbn13": isbn, "name": name, "release_date": when, "number": number, "novel": bool(NOVEL_TAG.search(title)),
            "special": form == "BB" or bool(SPECIAL.search(title)), "publisher": product.findtext(f".//{ONIX}PublisherName") or ""}


def registry_book(isbn: str) -> dict | None:
    return read_onix(providers.http_text(API + "isbn=" + isbn))


def registry_dates(isbns: list[str]) -> dict[str, str | None]:
    """Exact release dates, a few books at a time. Stops at the first problem and keeps what it has."""
    out, isbns = {}, list(dict.fromkeys(isbns))[:MOST]
    for i in range(0, len(isbns), BATCH):
        time.sleep(PAUSE)
        try:
            out |= {b["isbn13"]: b["release_date"] for b in REGISTRY.call("rows", isbns[i:i + BATCH])}
        except providers.Unavailable:
            break  # the volumes are still worth having without dates
    return out


# --- publishers' lists ----------------------------------------------------
def block(isbn: str) -> str | None:
    """The start of a Polish ISBN that belongs to one publisher, or None if that covers 10,000 books or more."""
    if not isbn.startswith("97883"):
        return None
    n = int(isbn[5:9])  # how long the publisher's part is depends on where it starts
    length = 4 if 7000 <= n < 8500 else 5 if 6000 <= n < 7000 or 8500 <= n < 9000 else 6 if n >= 9000 else 0
    return isbn[:5 + length] if length else None


def _read_list(prefix: str, since: str | None) -> list[dict]:
    query = {"prefix": prefix, "max": 100, **({"dateFrom": since} if since else {})}
    url, out = API + urllib.parse.urlencode(query), []
    for _ in range(12):  # at most 1,000 books, a hundred at a time
        time.sleep(PAUSE)
        rows, url = REGISTRY.call("page", url) or ([], None)
        out += rows
        if not url:
            return out
    raise providers.Unavailable("e-ISBN sent an endless list")


def _refresh(prefix: str, may_read_all: bool) -> bool:
    """Bring a publisher's list up to date, at most once a day. -> whether all of it was read"""
    today = date.today()
    with db.read() as con:
        old = con.execute("SELECT * FROM registry_blocks WHERE prefix=?", (prefix,)).fetchone()
    if old and old["checked"] == today.isoformat() or not old and not may_read_all:
        return False
    everything = not old or may_read_all and old["read_on"] <= (today - timedelta(days=FULL_READ)).isoformat()
    # A day of overlap, for changes made later on the day it was last checked.
    rows = _read_list(prefix, None if everything else (date.fromisoformat(old["checked"]) - timedelta(days=1)).isoformat())
    read_on = today.isoformat() if everything else old["read_on"]
    with db.write() as con:
        con.execute("INSERT INTO registry_blocks VALUES (?1,?2,?3) ON CONFLICT (prefix) DO UPDATE SET read_on=?2, checked=?3",
                    (prefix, read_on, today.isoformat()))
        if everything:
            con.execute("DELETE FROM registry_books WHERE prefix=?", (prefix,))
        con.executemany("INSERT OR REPLACE INTO registry_books VALUES (?,?,?,?,?,?,?,?)", [
            (b["isbn13"], prefix, b["name"], b["number"], b["release_date"], b["novel"], b["special"], b["publisher"])
            for b in rows if b["isbn13"].startswith(prefix)])
    return everything


def publisher_lists(isbns: list[str]) -> tuple[list[dict], set[str]]:
    """Everything known from the publishers of these books, the most telling ISBN first. -> (books, ISBN beginnings covered)

    Two publishers at most, and only one long list read per search: another can wait for the next one.
    """
    wanted = list(dict.fromkeys(b for b in map(block, isbns) if b))[:2]
    if not wanted:
        return [], set()
    marks = ",".join("?" * len(wanted))
    family = (f"SELECT DISTINCT prefix FROM registry_books WHERE prefix IN ({marks}) OR publisher IN "
              f"(SELECT publisher FROM registry_books WHERE prefix IN ({marks}) AND publisher != '')")

    def related() -> list[str]:  # a publisher that uses up its numbers is given more
        with db.read() as con:
            return [r[0] for r in con.execute(family, wanted * 2)]

    with _reading:
        try:
            may_read_all = True
            for prefix in wanted:
                if _refresh(prefix, may_read_all):
                    may_read_all = False
            for prefix in related():
                _refresh(prefix, False)
        except providers.Unavailable:
            pass  # what was saved earlier still helps
        prefixes = [*{*wanted, *related()}]
        marks = ",".join("?" * len(prefixes))
        with db.read() as con:
            covered = {r[0] for r in con.execute(f"SELECT prefix FROM registry_blocks WHERE prefix IN ({marks})", prefixes)}
            return [{**dict(r), "number": r["number_milli"]} for r in con.execute(
                f"SELECT * FROM registry_books WHERE prefix IN ({marks})", prefixes)], covered


def saved_with(words: set[str]) -> list[str]:
    """ISBNs of saved books with these words in their name, for a series the library does not have."""
    with db.read() as con:
        return [r["isbn13"] for r in con.execute("SELECT isbn13, name FROM registry_books") if words and words <= set(fold(r["name"]).split())]


# --- together -------------------------------------------------------------
def combine(bibs: list[dict], dates: dict[str, str | None], extra: list[dict] = ()) -> list[dict]:
    """-> [{name, head, media, volumes: {number: {isbn13, release_date, rrp, currency}}}]"""
    groups: dict[tuple, dict] = {}
    for r in bibs:
        g = groups.setdefault((fold(r["name"]), r["media"]), {"name": r["name"], "head": r["head"], "media": r["media"],
                                                              "author": "", "publisher": "", "rows": {}})
        g["author"] = g["author"] or r.get("author", "")
        g["publisher"] = r.get("publisher") or g["publisher"]
        g["rows"].setdefault(r["number"], []).append({**r, "release_date": dates.get(r["isbn13"])})

    # Books only the registry knows. It does not say manga or novel, so they join the library's books of the same name.
    known = {r["isbn13"]: r["media"] for r in bibs}
    by_name: dict[tuple, list[dict]] = {}
    for b in extra:
        by_name.setdefault((fold(b["name"]), b["novel"]), []).append(b)
    for (key, novel), rows in by_name.items():
        named = {m for n, m in groups if n == key}
        media = {known[b["isbn13"]] for b in rows if b["isbn13"] in known} or named
        if novel:
            media = named & {"light_novel", "other"} or {"light_novel"}
        if len(media) > 1:
            continue  # the same title as manga and novel: cannot tell which these volumes are
        kind, name = next(iter(media), None), rows[0]["name"]
        for b in rows:
            if b["isbn13"] not in known:
                g = groups.setdefault((key, kind), {"name": name, "head": re.split(r"[.:]\s|\s[-–]\s|-\s", name, maxsplit=1)[0].strip(),
                                                    "media": kind, "author": "", "publisher": "", "rows": {}})
                g["rows"].setdefault(b["number"], []).append({**b, "rrp": None})

    out = []
    for g in groups.values():
        volumes = {}
        for number, rows in g["rows"].items():
            # The ordinary paperback, first printing.
            r = min(rows, key=lambda r: (r["special"], r["release_date"] is None, r["release_date"] or "", r.get("month") or (9999, 1)))
            price = r["rrp"] or next((x["rrp"] for x in rows if x["rrp"] and x["isbn13"] == r["isbn13"]), None)
            volumes[number] = {"isbn13": r["isbn13"], "release_date": r["release_date"], "rrp": price, "currency": "PLN"}
        out.append({"name": g["name"], "head": g["head"], "media": g["media"], "volumes": volumes,
                    "author": g["author"], "publisher": g["publisher"]})
    return out


def search(title: str, isbns: list[str] = ()) -> list[dict]:
    """isbns: ones you already have from the series, which show who publishes it.

    Raises providers.Unavailable when the library cannot be asked. Without the registry there is just less to show.
    """
    bibs, want = LIBRARY.call("rows", title), set(fold(title).split())
    near = [r for r in bibs if want <= set(fold(r["name"]).split())]
    comics = sorted((r for r in near if r["media"] != "other"), key=lambda r: r["year"] or 0, reverse=True)
    hints = [*isbns, *(r["isbn13"] for r in comics)]
    books, covered = publisher_lists(hints if any(map(block, hints)) else saved_with(want))
    dates = {b["isbn13"]: b["release_date"] for b in books}
    dates |= registry_dates([r["isbn13"] for r in near if block(r["isbn13"]) not in covered])
    return combine(bibs, dates, [b for b in books if b["number"] is not None and want <= set(fold(b["name"]).split())])


class Library(providers.Provider):
    name = "National Library of Poland"

    def rows(self, title):
        return catalogue(title)

    def books(self, query):
        """query: ('author' | 'title' | 'isbnIssn', text)"""
        field, text = query
        return bibs(pages=15, kind="książka", language="polski", **{field: text})


class Registry(providers.Provider):
    name = "e-ISBN"

    def page(self, url):
        """-> (printed books, address of the next page or None)"""
        root = ET.fromstring(providers.http_text(url))
        more = next((v for k, v in root.attrib.items() if k.endswith("nextPage")), None)
        return [b for b in map(read_product, root.findall(f"{ONIX}Product")) if b], more if more and more.startswith(API) else None

    def rows(self, isbns):
        with ThreadPoolExecutor(BATCH) as pool:
            return [b for b in pool.map(registry_book, isbns) if b]

    def isbn(self, isbn):
        if not isbn.startswith("97883"):
            return None
        b = registry_book(isbn)
        return b and {"title": f"{b['name']} {domain.format_number(b['number'])}" if b["number"] is not None else b["name"],
                      "release_date": b["release_date"]}


LIBRARY, REGISTRY = Library(), Registry()
providers.PROVIDERS.insert(0, REGISTRY)
