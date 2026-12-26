"""Polish editions: volumes, ISBNs, prices and dates.

Two public sources are combined:
  * data.bn.org.pl  - National Library of Poland catalogue. Says manga or novel and gives cover prices.
  * e-isbn.pl       - Poland's ISBN registry. Exact dates, and books announced but not yet out.
Neither is complete alone: some publishers skip the registry, and the library only lists published books.
"""
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import domain, providers
from .wiki import fold

MONTHS = {m: i for i, m in enumerate(
    "styczen luty marzec kwiecien maj czerwiec lipiec sierpien wrzesien pazdziernik listopad grudzien".split(), 1)}
SPECIAL = re.compile(r"twarda|specjaln|limitowan|kolekcjonersk|zintegrowan", re.I)
DIGITAL = re.compile(r"pdf|epub|mobi|e-?book|online|elektron", re.I)
NOVEL_TAG = re.compile(r"\(\s*(LN|light novel|powie[sś][cć])\s*\)|\blight novel\b", re.I)
LN_PUBLISHERS = re.compile(r"\b(kotori|waneko|studio jg|fantastica|dango|yumegari|mangarden)\b")
ONIX = "{http://ns.editeur.org/onix/3.0/reference}"
BATCH, PAUSE = 4, 0.5  # how many books to ask the registry about at once, and the seconds to wait between requests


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
    if product is None:
        return None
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
    return {"isbn13": isbn, "name": tidy(title), "novel": bool(NOVEL_TAG.search(title)), "release_date": when,
            "number": number_of(product.findtext(f".//{ONIX}PartNumber") or ""),
            "special": form == "BB" or bool(SPECIAL.search(title))}


def registry_book(isbn: str) -> dict | None:
    return read_onix(providers.http_text("https://e-isbn.pl/IsbnWeb/api.xml?isbn=" + isbn))


def registry(title: str) -> list[dict]:
    """Everything the registry lists under this title, announced books included."""
    want, found, offset = set(fold(title).split()), [], 0
    while offset < 150:
        if offset:
            time.sleep(PAUSE)
        html = providers.http_text("https://e-isbn.pl/IsbnWeb/start/search.html?" + urllib.parse.urlencode(
            {"szukaj_fraza": title, "gdzie": "wszystkie", "offset": offset, "max": 50}))
        rows = []
        for m in re.finditer(r">\s*(97[89][-\d]{10,14})\s*</a>\s*</td>\s*<td[^>]*>(.*?)</td>", html, re.S):
            rows.append((polish_isbn(m[1]), fold(re.sub(r"<[^>]+>", " ", m[2]))))
        new = [i for i, text in rows if i and i not in found and want <= set(text.split())]
        found += new
        if not rows or not new:
            break
        offset += len(rows)
    found, books = found[:150], []
    with ThreadPoolExecutor(BATCH) as pool:
        for i in range(0, len(found), BATCH):
            time.sleep(PAUSE)
            books += pool.map(registry_book, found[i:i + BATCH])  # waits for the whole batch
    return [b for b in books if b and b["number"] is not None]


# --- together -------------------------------------------------------------
def combine(bibs: list[dict], books: list[dict]) -> list[dict]:
    """-> [{name, head, media, volumes: {number: {isbn13, release_date, rrp, currency}}}]"""
    dates = {b["isbn13"]: b["release_date"] for b in books}
    groups: dict[tuple, dict] = {}

    def add(name, head, media, r, when):
        g = groups.setdefault((fold(name), media), {"name": name, "head": head, "media": media, "author": "", "publisher": "", "rows": {}})
        g["author"] = g["author"] or r.get("author", "")
        g["publisher"] = r.get("publisher") or g["publisher"]
        g["rows"].setdefault(r["number"], []).append({**r, "release_date": when})

    for r in bibs:
        add(r["name"], r["head"], r["media"], r, dates.get(r["isbn13"]))

    known = {r["isbn13"]: r["media"] for r in bibs}
    by_name: dict[tuple, list[dict]] = {}
    for b in books:
        by_name.setdefault((fold(b["name"]), b["novel"]), []).append(b)
    for (key, novel), rows in by_name.items():
        named = {m for n, m in groups if n == key}
        media = {known[b["isbn13"]] for b in rows if b["isbn13"] in known} or named
        if novel:
            media = {"light_novel"}
        if len(media) > 1:
            continue  # the same title as manga and novel: cannot tell which the extra volumes are
        for b in rows:
            if b["isbn13"] not in known:
                name = b["name"]
                head = re.split(r"[.:]\s|\s[-–]\s|-\s", name, maxsplit=1)[0].strip()
                add(name, head, next(iter(media), None), {**b, "rrp": None}, b["release_date"])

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


def search(title: str) -> list[dict]:
    """Raises providers.Unavailable only when both sources fail."""
    bibs = books = None
    problem = None
    for source, query in ((LIBRARY, title), (REGISTRY, title)):
        try:
            got = source.call("rows", query)
        except providers.Unavailable as e:
            problem = e
            continue
        if source is LIBRARY:
            bibs = got
        else:
            books = got
    if bibs is None and books is None:
        raise problem
    return combine(bibs or [], books or [])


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

    def rows(self, title):
        return registry(title)

    def isbn(self, isbn):
        if not isbn.startswith("97883"):
            return None
        b = registry_book(isbn)
        return b and {"title": f"{b['name']} {domain.format_number(b['number'])}" if b["number"] is not None else b["name"],
                      "release_date": b["release_date"]}


LIBRARY, REGISTRY = Library(), Registry()
providers.PROVIDERS.insert(0, REGISTRY)
