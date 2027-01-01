"""Finds a series' volumes, ISBNs and release dates from its title, and keeps them current."""
import json
import re
import threading
import time
import urllib.parse
from datetime import date

from . import config, db, domain, poland, providers, repo, wiki
from .wiki import fold

MAX_PAGES = 14


def variants(title: str) -> tuple[str, str]:
    """Title split at a real subtitle break: 'Re:ZERO -Starting Life-' -> ('Re:ZERO', 'Starting Life')"""
    parts = re.split(r":\s+|\s+[-–—~]\s*|\s+\(", title.strip(), maxsplit=1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def _related(title: str, page: str) -> bool:
    a, b = fold(title).split(), fold(wiki.base_title(page)).split()
    n = min(len(a), len(b))
    return bool(n) and a[:n] == b[:n]


# These have their own volumes and ISBNs, and are often numbered differently from the ordinary books.
EDITION = re.compile(r"\b(?:edition|deluxe|omnibus|collector'?s|box ?set|(?:\d|two|three)-in-(?:1|one))\b", re.I)


def score(title: str, group: wiki.Group) -> int:
    """3 = the same name, 2 = the same name without its subtitle, 1 = perhaps another edition: offer it only, 0 = something else."""
    head, sub = variants(title)
    full, base, name = fold(re.sub(r"\((light novel|manga|novel)\)", "", title, flags=re.I)), \
        fold(wiki.base_title(group.page)), fold(group.name)
    if name:
        return 3 if full in (name, f"{base} {name}") else 0
    if full == base:
        return 3
    if EDITION.search(sub.replace("’", "'")):
        return 1 if fold(head) == base else 0
    # 'Series: Year 4' must not quietly match 'Series', so a subtitle with a number never counts.
    return 2 if fold(head) == base and not re.search(r"\d", sub) else 0


class Wikipedia(providers.Provider):
    name = "Wikipedia"
    API = "https://en.wikipedia.org/w/api.php?"
    # Wikipedia allows 10 requests a minute from a program that gives no contact address.
    pace = providers.Pace(most=9, for_updates=6)

    def _get(self, **q):
        self.pace.wait()
        return providers.http_json(self.API + urllib.parse.urlencode({"format": "json", "formatversion": 2, **q}))

    def pages(self, titles: list[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        todo, extra = list(dict.fromkeys(titles))[:MAX_PAGES], {}
        while todo:
            data = self._get(action="query", prop="revisions", rvprop="content", rvslots="main", redirects=1,
                             titles="|".join(todo))
            got = {p["title"]: p["revisions"][0]["slots"]["main"]["content"]
                   for p in data.get("query", {}).get("pages", []) if p.get("revisions")}
            extra.update(got)
            if not out:
                out = dict(got)
            # Long lists are often split over sub-pages that are pulled in with {{:Page name}}.
            linked = {m for text in got.values() for m in wiki.TRANSCLUDE.findall(text)}
            todo = [t for t in linked if t not in extra][:MAX_PAGES] if len(extra) < MAX_PAGES else []
        return {t: wiki.TRANSCLUDE.sub(lambda m: "\n" + extra.get(m[1], "") + "\n", text) for t, text in out.items()}

    def search(self, title: str) -> list[str]:
        found: list[str] = []
        for q in dict.fromkeys((title, variants(title)[0])):
            words = " ".join(re.sub(r'["~\\\-–—|:]', " ", q).split())
            data = self._get(action="query", list="search", srlimit=8, srprop="",
                             srsearch=f'{words} hastemplate:"Graphic novel list"')
            found += [s["title"] for s in data.get("query", {}).get("search", [])]
        return [p for p in dict.fromkeys(found) if _related(title, p)]


class GoogleList(providers.Provider):
    """Volume lists from Google Books. Needs an API key: Google gives keyless requests no quota."""
    name = "Google Books"

    def volumes(self, arg: tuple[str, str]) -> dict:
        title, media = arg
        want, out = fold(variants(title)[0] if not re.search(r"\d", title) else title), {}
        for start in (0, 40, 80):
            q = {"q": f'intitle:"{title}"', "printType": "books", "langRestrict": "en", "maxResults": 40,
                 "startIndex": start, "country": "GB", "key": config.GOOGLE_BOOKS_API_KEY}
            items = providers.http_json("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(q)).get("items") or []
            for it in items:
                self._add(it, title, want, media, out)
            if len(items) < 40:
                break
        return out

    @staticmethod
    def _add(item: dict, title: str, want: str, media: str, out: dict) -> None:
        info = item.get("volumeInfo") or {}
        text = f"{info.get('title', '')} {info.get('subtitle', '')}"
        m = re.search(r"^(.*?)[\s,:(\-]*\b(?:vol(?:ume)?\.?|book)\s*(\d{1,3}(?:\.\d)?)\b(.*)$", text, re.I)
        if not m:
            return
        kind = "light_novel" if re.search(r"light novel", text, re.I) else "manga" if re.search(r"\bmanga\b", text, re.I) else None
        if kind and media in ("light_novel", "manga") and kind != media:
            return
        name = fold(re.sub(r"\(?\b(light novel|manga)\b\)?", "", m[1], flags=re.I))
        if name not in (want, fold(title)):
            return
        isbn = next((x["identifier"] for x in info.get("industryIdentifiers") or [] if x.get("type") == "ISBN_13"), None)
        if not isbn or not domain.valid13(isbn):
            return
        number, ebook = domain.parse_number(m[2]), bool((item.get("saleInfo") or {}).get("isEbook"))
        if number not in out or (out[number]["ebook"] and not ebook):
            out[number] = {"isbn13": isbn, "release_date": providers.full_date(info.get("publishedDate")), "ebook": ebook}


WIKIPEDIA, GOOGLE = Wikipedia(), GoogleList()


# --- finding candidates ---------------------------------------------------
def _candidates_from(pages: dict[str, str]) -> list[dict]:
    """Merge the lists on several pages: drop repeats, join a list split over pages."""
    merged: list[dict] = []
    groups = [g for page, text in pages.items() for g in wiki.parse(page, text)]
    for g in sorted(groups, key=lambda g: -len(g.volumes)):
        base = wiki.base_title(g.page)
        for c in merged:
            if (c["base"], fold(c["name"]), c["media"], c["part"]) != (base, fold(g.name), g.media, g.part):
                continue
            shared = c["volumes"].keys() & g.volumes.keys()
            if shared and all(c["volumes"][n] == g.volumes[n] for n in shared) and len(shared) == len(g.volumes):
                break
            if not shared:
                c["volumes"].update(g.volumes)
                c["pages"].append(g.page)
                break
        else:
            merged.append({"base": base, "name": g.name, "media": g.media, "part": g.part, "pages": [g.page],
                           "volumes": dict(g.volumes), "group": g})
    return merged


def polish_query(title: str) -> str:
    """The main title: subtitles are punctuated differently from one catalogue to the next."""
    head = re.split(r"\.\s+", variants(title)[0])[0]
    return " ".join(re.sub(r"[^\w:']+", " ", head if len(fold(head)) >= 4 else title).split())


def polish_score(title: str, group: dict) -> int:
    full, name, base = fold(poland.tidy(title)), fold(group["name"]), fold(group["head"])
    if full == name:
        return 3
    head = fold(re.split(r"\.\s+", variants(title)[0])[0])
    if head != base:
        return 0
    # 'Frieren' is enough for 'Frieren. U kresu drogi'. A different subtitle may be a spin-off: offer, do not assume.
    return 2 if full == base else 1


def find_polish(title: str, media: str, isbns: list[str] = ()) -> list[dict]:
    query, out = polish_query(title), []
    for g in poland.search(query, isbns):
        points = polish_score(title, g)
        if g["media"] is None and media == "light_novel":
            points = min(points, 1)  # most likely the manga: offer it, do not assume
        # The catalogue calls some light novels simply novels.
        prose = {"light_novel", "other"}
        fits = g["media"] is None or media == "other" or g["media"] == media or {g["media"], media} == prose
        if points or fold(query) in fold(g["name"]):
            out.append({"provider": "poland", "base": g["head"], "name": g["name"], "media": g["media"], "part": 0,
                        "pages": [], "volumes": g["volumes"], "query": query, "author": g["author"], "publisher": g["publisher"], "rank": (points if fits else 0, g["media"] == media, 0)})
    out.sort(key=lambda c: (c["rank"], len(c["volumes"])), reverse=True)
    if out and out[0]["rank"][0] >= 2 and (len(out) == 1 or out[1]["rank"] < out[0]["rank"]):
        out[0]["best"] = True
    return out


def find(title: str, media: str, region: str = "GB", auto: bool = False, isbns: list[str] = ()) -> tuple[list[dict], list[str]]:
    """Candidates, best first. In Poland, Polish editions lead and an English list is only ever offered."""
    if region != "PL":
        return find_english(title, media)
    found, problems = [], []
    try:
        found = find_polish(title, media, isbns)
    except providers.Unavailable as e:
        problems.append(str(e))
    if auto and found and found[0].get("best"):
        return found, problems
    english, more = find_english(title, media)
    for c in english:
        c.pop("best", None)
    return (found[:8] + english)[:12], problems + more


def find_english(title: str, media: str) -> tuple[list[dict], list[str]]:
    """-> (candidates best first, problems). A candidate marked 'best' is safe to use without asking."""
    out, problems = [], []
    try:
        names = WIKIPEDIA.call("search", title)
        pages = WIKIPEDIA.call("pages", names) if names else {}
        for c in _candidates_from(pages):
            points = score(title, c.pop("group"))
            fits = c["media"] is None or media == "other" or c["media"] == media
            c.update(provider="wikipedia", rank=(points if fits else 0, c["media"] == media, -c["part"]))
            out.append(c)
    except providers.Unavailable as e:
        problems.append(str(e))
    out.sort(key=lambda c: (c["rank"], len(c["volumes"])), reverse=True)
    if out and out[0]["rank"][0] >= 2 and (len(out) == 1 or out[1]["rank"] < out[0]["rank"]):
        out[0]["best"] = True
    elif config.GOOGLE_BOOKS_API_KEY:
        try:
            volumes = GOOGLE.call("volumes", (title, media))
            if volumes:
                # Offered, never chosen automatically: these listings do not reliably tell manga from novels.
                out.insert(0, {"provider": "google", "base": title, "name": "", "media": None, "part": 0,
                               "pages": [], "volumes": volumes, "query": [title, media]})
        except providers.Unavailable as e:
            problems.append(str(e))
    return out[:10], problems


def source_of(c: dict) -> dict:
    keys = ("provider", "pages", "base", "name", "media", "part", "query")
    return {k: c[k] for k in keys if k in c}


def reload(source: dict, isbns: list[str] = ()) -> dict | None:
    """Fetch a linked list again. None when it can no longer be found there."""
    if source["provider"] == "google":
        if not config.GOOGLE_BOOKS_API_KEY:
            raise providers.Unavailable("Some lists come from Google Books, which needs your key. Add it in Settings")
        volumes = GOOGLE.call("volumes", tuple(source["query"]))
        return {**source, "volumes": volumes} if volumes else None
    if source["provider"] == "poland":
        named = [g for g in poland.search(source["query"], isbns) if fold(g["name"]) == fold(source["name"])]
        same = [g for g in named if g["media"] == source["media"]]
        # A list found only in the registry learns whether it is manga once the library has a volume of it.
        g = same[0] if same else named[0] if source["media"] is None and len(named) == 1 else None
        return g and {**source, "media": g["media"], "volumes": g["volumes"], "author": g["author"], "publisher": g["publisher"]}
    pages = WIKIPEDIA.call("pages", source["pages"])
    want = (fold(source["name"]), source["media"], source["part"])
    return next((c for c in _candidates_from(pages) if (fold(c["name"]), c["media"], c["part"]) == want), None)


# --- applying a list to a series -----------------------------------------
def apply(con, series_id: int, candidate: dict, source: dict, add_all: bool) -> dict:
    """Add missing volumes to the wishlist and fill blanks. Your own entries always win.

    add_all=False (daily check) only adds volumes that are new to the list, so one you deleted stays deleted.
    """
    row = con.execute("SELECT source, media_type FROM series WHERE id=?", (series_id,)).fetchone()
    if not row:
        raise repo.NotFound("That series no longer exists")
    if row["media_type"] == "audiobook":
        raise ValueError("A print volume list cannot be used for audiobooks")
    seen = set(json.loads(row["source"] or "{}").get("seen", []))
    report = {"added": 0, "isbns": 0, "dates": 0, "moved": 0}
    existing: dict[int, list] = {}
    for v in con.execute("SELECT * FROM volumes WHERE series_id=?", (series_id,)):
        existing.setdefault(v["number_milli"], []).append(v)
    for number, info in sorted(candidate["volumes"].items()):
        rows = existing.get(number)
        if not rows:
            if add_all or number not in seen:
                vid = repo.save_volume(con, {"series_id": series_id, "number_milli": number, "status": "wishlist",
                                             "isbn13": info["isbn13"], "release_date": info["release_date"],
                                             "rrp": info.get("rrp"), "currency": info.get("currency")})
                con.execute("UPDATE volumes SET auto_date=? WHERE id=?", (info["release_date"], vid))
                report["added"] += 1
            continue
        v = next((r for r in rows if r["format"] == "physical"), None)
        if not v:  # you hold the digital edition, which has its own ISBN and date
            continue
        if info["isbn13"] and not v["isbn13"]:
            con.execute("UPDATE volumes SET isbn13=?, isbn10=? WHERE id=?",
                        (info["isbn13"], domain.to10(info["isbn13"]), v["id"]))
            report["isbns"] += 1
        if info.get("rrp") and v["rrp"] is None and v["currency"] == info["currency"]:
            con.execute("UPDATE volumes SET rrp=? WHERE id=?", (info["rrp"], v["id"]))
        new = info["release_date"]
        if new and new != v["release_date"] and (not v["release_date"] or v["release_date"] == v["auto_date"]):
            con.execute("UPDATE volumes SET release_date=?, auto_date=? WHERE id=?", (new, new, v["id"]))
            report["moved" if v["release_date"] else "dates"] += 1
    for field in ("author", "publisher"):
        if candidate.get(field):
            con.execute(f"UPDATE series SET {field}=? WHERE id=? AND {field}=''", (candidate[field], series_id))
    saved = {**source, "seen": sorted(seen | candidate["volumes"].keys()), "checked": date.today().isoformat()}
    con.execute("UPDATE series SET source=? WHERE id=?", (json.dumps(saved), series_id))
    return report


def fill_author(series_id: int, title: str, media: str) -> None:
    """Manga and light novels often arrive without an author. Take it from AniList if the title matches exactly."""
    if media == "other":
        return
    with db.read() as con:
        row = con.execute("SELECT author FROM series WHERE id=?", (series_id,)).fetchone()
    if not row or row["author"]:
        return
    try:
        results = providers.ANILIST.call("series", title)
    except providers.Unavailable:
        return
    author = next((r["author"] for r in results if r["author"] and r["media_type"] == media
                   and fold(title) in [fold(n) for n in r["names"]]), None)
    if author:
        with db.write() as con:
            con.execute("UPDATE series SET author=? WHERE id=? AND author=''", (author, series_id))


# --- short-lived memory of what was offered, so choosing does not search twice ---
SOURCES = {"wikipedia": "Wikipedia", "google": "Google Books", "poland": "National Library of Poland and e-ISBN"}
_offers: dict[int, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def offer(series_id: int, candidates: list[dict]) -> list[dict]:
    with _lock:
        for k in [k for k, (t, _) in _offers.items() if time.monotonic() - t > 3600]:
            del _offers[k]
        _offers[series_id] = (time.monotonic(), candidates)
    today = date.today().isoformat()
    out = []
    for i, c in enumerate(candidates):
        numbers = sorted(c["volumes"])
        out.append({
            "index": i, "name": c["name"] or c["base"], "media": c["media"], "part": c["part"], "best": bool(c.get("best")),
            "provider": SOURCES[c["provider"]], "edition": "Polish" if c["provider"] == "poland" else "English",
            "page": c["pages"][0] if c["pages"] else "", "numbers": numbers,
            "upcoming": sum((v["release_date"] or "") >= today for v in c["volumes"].values()),
        })
    return out


def offered(series_id: int, index) -> dict:
    with _lock:
        _, candidates = _offers.get(series_id, (0, []))
    if not isinstance(index, int) or not 0 <= index < len(candidates):
        raise ValueError("Those results have expired. Search again.")
    return candidates[index]
