"""Search for any book by author, title or ISBN, and add what you find."""
import re
import urllib.parse

from . import config, covers, db, domain, poland, providers, repo
from .wiki import fold

MAX_RESULTS = 150
VOLUME = re.compile(r"^(.*?)[\s,:(\-–]*(?:\b(?:vol(?:ume)?|tom|t|cz)\b\.?|#)\s*(\d{1,3}(?:\.\d)?)\b", re.I)


def _entry(**kw) -> dict:
    base = {"kind": "book", "title": "", "author": "", "media": "other", "publisher": "", "year": None, "isbn13": None,
            "rrp": None, "currency": None, "release_date": None, "cover_url": None, "volumes": [], "source": ""}
    return {**base, **kw}


def _media(text: str) -> str:
    if re.search(r"\baudio[ -]?book(?:s|i)?\b", text, re.I):
        return "audiobook"
    return "light_novel" if re.search(r"light novel", text, re.I) else "manga" if re.search(r"\bmanga\b", text, re.I) else "other"


# --- Polish editions ------------------------------------------------------
def _polish(by: str, text: str) -> list[dict]:
    rows = poland.LIBRARY.call("books", (by, text))
    want = set(fold(text).split())
    if by == "author":  # the catalogue also returns translators and books about the author
        rows = [r for r in rows if any(want <= set(fold(a).split()) for a in r["authors"])]
    elif by == "title":
        rows = [r for r in rows if want <= set(fold(r["name"]).split())]
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault((fold(r["name"]), r["media"], r["number"] is not None), []).append(r)
    out = []
    for (_, media, numbered), rows in groups.items():
        # The newest ordinary edition is the one still in the shops.
        rows.sort(key=lambda r: (not r["special"], r["year"] or 0, r["month"] or (0, 0)), reverse=True)
        top = rows[0]
        common = dict(title=top["name"], author=top["author"], media=media, publisher=top["publisher"], year=top["year"],
                      source="National Library of Poland", currency="PLN")
        if not numbered:
            out.append(_entry(**common, isbn13=top["isbn13"], rrp=top["rrp"]))
            continue
        volumes = {}
        for r in rows:
            volumes.setdefault(r["number"], {"number": domain.format_number(r["number"]), "isbn13": r["isbn13"], "rrp": r["rrp"],
                                             "currency": "PLN", "release_date": None})
        out.append(_entry(**common, kind="series", volumes=[volumes[n] for n in sorted(volumes)]))
    return out


# --- English editions, and extras for Polish ones -------------------------
class OpenLibraryBooks(providers.Provider):
    name = "Open Library"

    def books(self, query):
        by, text = query
        q = {"q": f'{by}:"{text}" language:eng', "limit": 100,
             "fields": "key,title,author_name,first_publish_year,isbn,cover_i,editions,editions.title,editions.isbn"}
        out = []
        for d in providers.http_json("https://openlibrary.org/search.json?" + urllib.parse.urlencode(q)).get("docs") or []:
            edition = ((d.get("editions") or {}).get("docs") or [{}])[0]
            isbn = _english_isbn([*(edition.get("isbn") or []), *(d.get("isbn") or [])])
            title = edition.get("title") or d.get("title")
            if title and isbn:
                out.append(_entry(title=title.strip(), author=", ".join((d.get("author_name") or [])[:2]), isbn13=isbn,
                                  year=d.get("first_publish_year"), media=_media(title), source=self.name,
                                  cover_url=f"https://covers.openlibrary.org/b/id/{int(d['cover_i'])}-L.jpg" if d.get("cover_i") else None))
        return out


def _english_isbn(codes: list[str]) -> str | None:
    for raw in codes:
        s = domain.clean_isbn(raw)
        s = domain.to13(s) if domain.valid10(s) else s
        if domain.valid13(s) and re.match(r"978[01]|9798", s):
            return s
    return None


class GoogleBooksSearch(providers.Provider):
    name = "Google Books"

    def books(self, query):
        by, text, lang = query
        out = []
        for start in (0, 40, 80):
            q = {"q": f'{"inauthor" if by == "author" else "intitle"}:"{text}"', "printType": "books", "langRestrict": lang,
                 "maxResults": 40, "startIndex": start, "country": "PL" if lang == "pl" else "GB",
                 "key": config.GOOGLE_BOOKS_API_KEY}
            items = providers.http_json("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(q)).get("items") or []
            for it in items:
                info = it.get("volumeInfo") or {}
                isbn = next((x["identifier"] for x in info.get("industryIdentifiers") or [] if x.get("type") == "ISBN_13"), "")
                if not info.get("title") or not domain.valid13(isbn) or (it.get("saleInfo") or {}).get("isEbook"):
                    continue
                cover, date = (info.get("imageLinks") or {}).get("thumbnail"), info.get("publishedDate") or ""
                title = f"{info['title']}: {info['subtitle']}" if info.get("subtitle") else info["title"]
                out.append(_entry(title=title, author=", ".join((info.get("authors") or [])[:2]), isbn13=isbn,
                                  publisher=info.get("publisher") or "", year=int(date[:4]) if date[:4].isdigit() else None,
                                  release_date=providers.full_date(date), media=_media(title), source=self.name,
                                  cover_url=re.sub(r"^http:", "https:", cover).replace("&edge=curl", "") if cover else None))
            if len(items) < 40:
                break
        return out


OPEN_LIBRARY, GOOGLE = OpenLibraryBooks(), GoogleBooksSearch()


def _merge(found: list[dict], extra: list[dict]) -> list[dict]:
    """Same ISBN or same title: fill blanks. Otherwise add."""
    by_isbn = {e["isbn13"]: e for e in found if e["isbn13"]}
    for e in found:
        by_isbn.update({v["isbn13"]: None for v in e["volumes"] if v["isbn13"]})
    titles = {(fold(e["title"]), e["media"]): e for e in found}
    for e in extra:
        if e["isbn13"] in by_isbn:
            same = by_isbn[e["isbn13"]]
            if same:
                for k, v in e.items():
                    if k not in ("title", "source") and not same[k] and v:
                        same[k] = v
            continue
        key = (fold(e["title"]), e["media"])
        if key in titles:
            if not titles[key]["cover_url"]:
                titles[key]["cover_url"] = e["cover_url"]
            continue
        titles[key] = by_isbn[e["isbn13"]] = e
        found.append(e)
    return found


def _group_volumes(found: list[dict]) -> list[dict]:
    """'Berserk, Vol. 1' and 'Berserk, Vol. 2' become one series."""
    out, groups = [], {}
    for e in found:
        m = VOLUME.match(e["title"]) if e["kind"] == "book" else None
        if not m or not m[1].strip():
            out.append(e)
            continue
        key = (fold(m[1]), e["media"])
        if key not in groups:
            groups[key] = {**e, "kind": "series", "title": m[1].strip(" ,:-–("), "isbn13": None, "release_date": None, "volumes": []}
            out.append(groups[key])
        g = groups[key]
        number = domain.format_number(domain.parse_number(m[2]))
        if all(v["number"] != number for v in g["volumes"]):
            g["volumes"].append({"number": number, "isbn13": e["isbn13"], "rrp": e["rrp"], "currency": e["currency"],
                                 "release_date": e["release_date"]})
    for g in groups.values():
        g["volumes"].sort(key=lambda v: domain.parse_number(v["number"]))
    return out


# --- searching ------------------------------------------------------------
def _by_isbn(isbn: str) -> tuple[list[dict], list[str]]:
    if isbn.startswith("97883"):
        try:
            rows = poland.LIBRARY.call("books", ("isbnIssn", isbn))
            r = next((r for r in rows if r["isbn13"] == isbn), None)
            if r:
                e = _entry(title=r["name"], author=r["author"], media=r["media"], publisher=r["publisher"], year=r["year"],
                           isbn13=isbn, rrp=r["rrp"], currency="PLN", source="National Library of Poland")
                if r["number"] is not None:
                    e.update(kind="series", isbn13=None, volumes=[{"number": domain.format_number(r["number"]), "isbn13": isbn,
                                                                   "rrp": r["rrp"], "currency": "PLN", "release_date": None}])
                return [e], []
        except providers.Unavailable:
            pass  # the registry may still know it
    got = providers.lookup_isbn(isbn)
    x = got["result"]
    if not x.get("title"):
        return [], got["problems"]
    return _group_volumes([_entry(title=x["title"], publisher=x.get("publisher") or "", isbn13=isbn, media=_media(x["title"]),
                                  release_date=x.get("release_date"), cover_url=x.get("cover_url"),
                                  source=" and ".join(got["sources"]))]), []


def search(text: str, by: str, lang: str) -> dict:
    text = " ".join(text.replace('"', " ").split())
    code = domain.clean_isbn(text)
    if domain.valid13(code) or domain.valid10(code):
        found, problems = _by_isbn(code if len(code) == 13 else domain.to13(code))
        return {"results": found, "problems": problems, "more": False}
    if by not in ("author", "title"):
        raise ValueError("Search by author or title")
    if len(fold(text)) < 2:
        return {"results": [], "problems": [], "more": False}

    found, problems = [], []
    try:
        found = _polish(by, text) if lang == "pl" else OPEN_LIBRARY.call("books", (by, text))
    except providers.Unavailable as e:
        problems.append(str(e))
    if config.GOOGLE_BOOKS_API_KEY:
        try:
            found = _merge(found, GOOGLE.call("books", (by, text, "pl" if lang == "pl" else "en")))
        except providers.Unavailable as e:
            problems.append(str(e))
    found = _group_volumes(found)
    want = fold(text)
    if by == "title":
        found.sort(key=lambda e: (fold(e["title"]) != want, not fold(e["title"]).startswith(want), -(e["year"] or 0)))
    else:
        found.sort(key=lambda e: (-(e["year"] or 0), fold(e["title"])))
    return {"results": found[:MAX_RESULTS], "problems": problems, "more": len(found) > MAX_RESULTS}


def mark_known(con, results: list[dict]) -> None:
    """Say which results are already in the library."""
    isbns = {r["isbn13"]: (r["series_id"], r["status"]) for r in con.execute(
        "SELECT isbn13, series_id, status FROM volumes WHERE isbn13 IS NOT NULL")}
    titles = {}
    for r in con.execute("SELECT s.id, s.title, s.media_type, s.total_volumes, "
                         "(SELECT status FROM volumes v WHERE v.series_id=s.id ORDER BY status='owned' DESC LIMIT 1) AS status FROM series s"):
        titles[(fold(r["title"]), r["media_type"])] = (r["id"], r["status"])
    for e in results:
        hit = isbns.get(e["isbn13"]) or next((isbns[v["isbn13"]] for v in e["volumes"] if v["isbn13"] in isbns), None) \
            or titles.get((fold(e["title"]), e["media"]))
        e["have"] = {"series_id": hit[0], "status": hit[1] if e["kind"] == "book" else None} if hit else None


# --- adding ---------------------------------------------------------------
def add(con, item: dict, status: str) -> int:
    """Create the book (as a one-volume title) or the series. Returns the series id."""
    single = item.get("kind") != "series"
    volumes = [{**item, "number": 1}] if single else item.get("volumes")
    if not isinstance(volumes, list) or not volumes or len(volumes) > 500 or not all(isinstance(v, dict) for v in volumes):
        raise ValueError("There is nothing to add")
    sid = repo.save_series(con, {
        "title": item.get("title") or "", "media_type": item.get("media") or "other", "author": item.get("author") or "",
        "publisher": item.get("publisher") or "", "status": "completed" if single else "ongoing", "total_volumes": 1 if single else None})
    audio = item.get("media") == "audiobook"
    for v in volumes:
        vid = repo.save_volume(con, {"series_id": sid, "number": v.get("number"),
                                     "format": v.get("format", "digital" if audio else "physical"),
                                     "asin": v.get("asin") if audio else None,
                                     "narrator": v.get("narrator", ""), "isbn13": v.get("isbn13"), "rrp": v.get("rrp"),
                                     "currency": v.get("currency"), "release_date": v.get("release_date"), "status": status})
        if not item.get("manual_date"):
            con.execute("UPDATE volumes SET auto_date=release_date WHERE id=?", (vid,))
    return sid


def fetch_cover(series_id: int, url: str) -> None:
    """Best effort, after the book is already saved."""
    try:
        name = covers.fetch(url)
        with db.write() as con:
            con.execute("UPDATE series SET cover_file=? WHERE id=? AND cover_file IS NULL", (name, series_id))
    except ValueError:
        pass
