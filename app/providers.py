"""Optional metadata lookups. Nothing here is needed for the app to work.

To add a source, subclass Provider, implement either method, and add it to PROVIDERS.
A source that times out, errors or rate-limits is rested for a while and reported as
unavailable; callers always get a normal (possibly empty) answer.
"""
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime

import certifi

from . import config

UA = f"Shelf/{config.VERSION} (self-hosted book tracker)"
TIMEOUT = 15
# Windows stores some root certificates only once another program has needed them, and Python then refuses the site.
TLS = ssl.create_default_context()
TLS.load_verify_locations(certifi.where())


stopping = threading.Event()  # set when the app is closing, so nothing waits any longer


class Unavailable(Exception):
    pass


class Pace:
    """Keeps a source under its limit of requests a minute. The daily update leaves some for you."""

    def __init__(self, most: int, for_updates: int):
        self.most, self.for_updates = most, for_updates
        self.updating = threading.local()  # .on is set in the thread that runs the daily update
        self._lock = threading.Lock()
        self.asked: deque[float] = deque()

    def wait(self) -> None:
        limit = self.for_updates if getattr(self.updating, "on", False) else self.most
        while not stopping.is_set():
            with self._lock:
                now = time.monotonic()
                while self.asked and now - self.asked[0] >= 61:
                    self.asked.popleft()
                if len(self.asked) < limit:
                    self.asked.append(now)
                    return
                pause = 61 - (now - self.asked[-limit])
            stopping.wait(pause)
        raise Unavailable("Shelf is closing")


def http_json(url: str, body: dict | None = None, headers: dict | None = None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=TLS) as r:
        return json.loads(r.read(16_000_000))


def http_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=TLS) as r:
        return r.read(16_000_000).decode("utf-8", "replace")


def full_date(text) -> str | None:
    """Accept only complete dates; '2026' or 'March 2026' would be a guess."""
    text = str(text or "").strip()
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    return None


class Provider:
    name = ""

    def __init__(self):
        self._rest_until = 0.0
        self._lock = threading.Lock()

    def isbn(self, isbn: str) -> dict | None:
        """-> {title, publisher, release_date, cover_url} (any may be missing) or None"""
        return None

    def series(self, query: str) -> list[dict]:
        """-> [{title, media_type, status, total_volumes, author, cover_url}]"""
        return []

    def ready(self) -> bool:
        return True

    def call(self, method: str, arg):
        if time.monotonic() < self._rest_until:
            raise Unavailable(f"{self.name} is resting after an error")
        try:
            try:
                return getattr(self, method)(arg)
            except urllib.error.HTTPError:
                raise
            except OSError as e:  # one dropped connection is not worth giving up over; a slow site is
                if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
                    raise
                time.sleep(1)
                return getattr(self, method)(arg)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None if method == "isbn" else []
            retry = e.headers.get("Retry-After", "") if e.headers else ""
            self._rest(min(int(retry), 3600) if retry.isdigit() else 300)
            raise Unavailable(f"{self.name} is rate-limiting" if e.code == 429 else
                              f"{self.name} returned an error ({e.code})") from None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError):  # ParseError is a SyntaxError
            self._rest(60)
            raise Unavailable(f"{self.name} could not be reached") from None

    def _rest(self, seconds: int):
        with self._lock:
            self._rest_until = time.monotonic() + seconds


class GoogleBooks(Provider):
    name = "Google Books"

    def ready(self):
        return bool(config.GOOGLE_BOOKS_API_KEY)

    def isbn(self, isbn):
        if not config.GOOGLE_BOOKS_API_KEY:
            return None  # Google gives keyless requests no quota, so asking would always fail
        q = {"q": f"isbn:{isbn}", "country": "GB", "key": config.GOOGLE_BOOKS_API_KEY}
        items = http_json("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(q)).get("items")
        if not items:
            return None
        info = items[0]["volumeInfo"]
        cover = (info.get("imageLinks") or {}).get("thumbnail")
        return {"title": info.get("title"), "publisher": info.get("publisher"),
                "release_date": full_date(info.get("publishedDate")),
                "cover_url": re.sub(r"^http:", "https:", cover).replace("&edge=curl", "") if cover else None}


class OpenLibrary(Provider):
    name = "Open Library"

    def isbn(self, isbn):
        key = f"ISBN:{isbn}"
        d = http_json("https://openlibrary.org/api/books?" + urllib.parse.urlencode(
            {"bibkeys": key, "format": "json", "jscmd": "data"})).get(key)
        if not d:
            return None
        return {"title": d.get("title"), "publisher": ((d.get("publishers") or [{}])[0]).get("name"),
                "release_date": full_date(d.get("publish_date")), "cover_url": (d.get("cover") or {}).get("large")}


class AniList(Provider):
    name = "AniList"
    QUERY = """query($q:String){Page(perPage:6){media(search:$q,type:MANGA){format status volumes
      title{english romaji} synonyms coverImage{large} staff(perPage:12,sort:RELEVANCE){edges{role node{name{full}}}}}}}"""
    STORY = re.compile(r"(Original (Story|Creator)|Story & Art|Story)$", re.I)
    ART = re.compile(r"Art$", re.I)
    STATUS = {"FINISHED": "completed", "HIATUS": "hiatus", "CANCELLED": "completed"}

    def author(self, media: dict) -> str:
        """Who wrote it and, for manga, who drew it. A light novel's illustrator is not its author."""
        credits = [(re.sub(r"\s*\(.*", "", e.get("role") or ""), e["node"]["name"]["full"])  # "Story (vols 1-5)"
                   for e in (media.get("staff") or {}).get("edges") or []]
        story = [name for role, name in credits if self.STORY.match(role)]
        art = [name for role, name in credits if self.ART.match(role)] if media["format"] != "NOVEL" else []
        return ", ".join(dict.fromkeys(story + art))

    def series(self, query):
        data = http_json("https://graphql.anilist.co", {"query": self.QUERY, "variables": {"q": query}})
        return [{
            "title": m["title"]["english"] or m["title"]["romaji"],
            "media_type": "light_novel" if m["format"] == "NOVEL" else "manga",
            "status": self.STATUS.get(m["status"], "ongoing"),
            "total_volumes": m["volumes"],
            "author": self.author(m),
            "names": [n for n in (m["title"]["english"], m["title"]["romaji"], *(m.get("synonyms") or [])) if n],
            "cover_url": (m.get("coverImage") or {}).get("large"),
            "source": self.name,
        } for m in data["data"]["Page"]["media"]]


ANILIST = AniList()
PROVIDERS: list[Provider] = [GoogleBooks(), OpenLibrary(), ANILIST]


def lookup_isbn(isbn: str) -> dict:
    """Ask each source in turn, filling blanks from the next one."""
    found: dict = {}
    sources, problems, answered = [], [], False
    for p in PROVIDERS:
        if type(p).isbn is Provider.isbn:
            continue
        try:
            got = p.call("isbn", isbn)
        except Unavailable as e:
            problems.append(str(e))
            continue
        answered = answered or p.ready()
        if got:
            sources.append(p.name)
            for k, v in got.items():
                if v and not found.get(k):
                    found[k] = v
        if all(found.get(k) for k in ("title", "publisher", "release_date", "cover_url")):
            break
    return {"found": bool(found), "result": found, "sources": sources, "problems": problems, "answered": answered}


def search_series(query: str) -> dict:
    results, problems = [], []
    for p in PROVIDERS:
        if type(p).series is Provider.series:
            continue
        try:
            results += p.call("series", query)
        except Unavailable as e:
            problems.append(str(e))
    return {"results": results, "problems": problems}
