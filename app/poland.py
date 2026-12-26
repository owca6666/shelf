"""Polish editions: volumes, ISBNs, prices and dates.

Two public sources are combined:
  * data.bn.org.pl  - National Library of Poland catalogue. Says manga or novel and gives cover prices.
  * e-isbn.pl       - Poland's ISBN registry. Exact dates, asked for by ISBN through its public API.
The registry's search by title is for people using its website and refuses programs, so the library decides which
volumes there are. Books that are only announced appear once the library lists them.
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
BATCH, PAUSE, MOST = 4, 0.5, 150  # the registry: books asked about at once, seconds before each batch, books per search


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
    return {"isbn13": isbn, "name": tidy(title), "release_date": when,
            "number": number_of(product.findtext(f".//{ONIX}PartNumber") or "")}


def registry_book(isbn: str) -> dict | None:
    return read_onix(providers.http_text("https://e-isbn.pl/IsbnWeb/api.xml?isbn=" + isbn))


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


# --- together -------------------------------------------------------------
def combine(bibs: list[dict], dates: dict[str, str | None]) -> list[dict]:
    """-> [{name, head, media, volumes: {number: {isbn13, release_date, rrp, currency}}}]"""
    groups: dict[tuple, dict] = {}
    for r in bibs:
        g = groups.setdefault((fold(r["name"]), r["media"]), {"name": r["name"], "head": r["head"], "media": r["media"],
                                                              "author": "", "publisher": "", "rows": {}})
        g["author"] = g["author"] or r.get("author", "")
        g["publisher"] = r.get("publisher") or g["publisher"]
        g["rows"].setdefault(r["number"], []).append({**r, "release_date": dates.get(r["isbn13"])})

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
    """Raises providers.Unavailable when the library cannot be asked. Without the registry, only dates are missing."""
    bibs, want = LIBRARY.call("rows", title), set(fold(title).split())
    return combine(bibs, registry_dates([r["isbn13"] for r in bibs if want <= set(fold(r["name"]).split())]))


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
