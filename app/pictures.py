"""Covers for Polish editions that an ISBN search misses.

Reprints often get a new ISBN, and older volumes leave the big shops. Yatta, a manga shop, keeps its whole
back catalogue listed under tidy names ("Atak Tytanow #14", "Overlord (LN) #02"), so one request can cover a series.
Swiat Ksiazki can also be searched by title. Only exact matches of name and number are accepted.
"""
import html
import re
import urllib.parse
from datetime import date, timedelta

from . import domain, prices, providers, repo
from .wiki import fold

PAGE = 80
IMAGES = "https://yatta-static.pl/"
ITEM = re.compile(r'<a href="(//yatta\.pl/[^"\s]+,\d+,p)" TITLE="([^>]*?)" name="[^>]*>\s*<img data-src="[^"]*img=([\w./-]+)"')
POLISH = re.compile(r"^(?P<head>.+?)\s*(?P<ln>\(LN\))?\s*#0*(?P<n>\d+(?:[.,]\d+)?)$", re.I)
IMPORT = re.compile(r"^(?P<head>.+?) vol\.? 0*(?P<n>\d+(?:[.,]\d+)?) (?P<kind>light novel|novel|gn manga|manga|gn)$", re.I)
VOLUME = re.compile(r"(?:#|\btom\s+|\bt\.\s*)0*(\d+(?:[.,]\d+)?)", re.I)


def squash(text: str) -> str:
    """'SPYxFAMILY' and 'Spy x Family' are the same name."""
    return fold(text).replace(" ", "")


def _number(text: str) -> str:
    return text.replace(",", ".").lstrip("0") or "0"


def read_items(page: str) -> tuple[list[dict], int]:
    """-> (books, how many products the page listed)"""
    out = []
    for href, name, image in ITEM.findall(page):
        name = " ".join(html.unescape(name).split())
        book = {"href": "https:" + href, "image": IMAGES + image, "polish": True, "ln": None, "number": None, "name": squash(name)}
        if m := POLISH.match(name):
            book.update(name=squash(m["head"]), number=_number(m["n"]), ln=bool(m["ln"]) or None)
        elif m := IMPORT.match(name):
            book.update(name=squash(m["head"]), number=_number(m["n"]), polish=False, ln="novel" in m["kind"].lower())
        out.append(book)
    return out, page.count('id="product_container_large"')


class Yatta(providers.Provider):
    name = "Yatta"

    def listing(self, arg):
        title, page = arg
        return read_items(providers.http_text("https://yatta.pl/katalog,0,s?" + urllib.parse.urlencode(
            {"katalog_typ": 4, "s": title, "A": page, "B": PAGE})))

    def novel(self, href):
        """Does the product page call it a light novel? None if it does not say."""
        text = " ".join(re.sub(r"<[^>]+>", " ", providers.http_text(href)).split())
        m = re.search(r"Rodzaj:(.{0,120}?)(?:Wydawca|Autor|Rysownik|ISBN)", text)
        return "light novel" in m[1].lower() if m else None


YATTA = Yatta()


def from_yatta(titles: list[str], media: str, rows: list[dict]) -> tuple[dict[int, str], bool]:
    """rows: volumes of one manga or light novel series. -> ({volume id: picture}, may the title alone be trusted)"""
    wanted, names, books = dict.fromkeys(r["id"] for r in rows), {squash(t) for t in titles}, []
    novel = media == "light_novel"

    def pick() -> dict[int, str]:
        polish = [b for b in books if b["polish"]]
        # With "(LN)" ones listed too, the plain ones are the manga.
        tagged = any(b["ln"] for b in polish)
        out = {}
        for r in rows:
            local = not r["isbn13"] or r["isbn13"].startswith("97883")
            fits = [b for b in (polish if local else books) if b["polish"] == local and b["number"] == r["number"] and (
                bool(b["ln"]) == novel if tagged or not local else True)]
            if len({b["image"] for b in fits}) == 1:
                out[r["id"]] = fits[0]
        return out

    for title in titles:
        for page in range(4):
            got, listed = YATTA.call("listing", (title, page))
            books += [b for b in got if b["name"] in names]
            if listed < PAGE or len(pick()) == len(wanted):
                break
        if len(pick()) == len(wanted):
            break
    found = pick()
    tagged = any(b["ln"] for b in books if b["polish"])
    plain = [b for b in found.values() if b["polish"]]
    if plain and not tagged and YATTA.call("novel", plain[0]["href"]) not in (novel, None):
        return {k: b["image"] for k, b in found.items() if not b["polish"]}, False  # the other kind of book, with the same name
    return {k: b["image"] for k, b in found.items()}, not tagged


def same_name(product: str, title: str, number: str | None) -> bool:
    """Stricter than prices.same_book, because here no ISBN vouches for the match."""
    if re.search(r"e-?book|audiobook|\bmp3\b|plik audio|\bvol\.|\((manga|light novel)\)|pakiet|zestaw", product, re.I):
        return False
    marks = list(VOLUME.finditer(product))
    if number is None:
        return len(fold(title).split()) > 1 and squash(product) == squash(title)
    return bool(marks) and _number(marks[-1][1]) == number and squash(product[:marks[-1].start()]) == squash(title)


def from_shop(rows: list[dict]) -> dict[int, str]:
    """rows: [{id, title, number}], at most prices.BATCH of them."""
    out = {}
    asked = tuple(f"{r['title']} {r['number'] or ''}".strip() for r in rows)
    for r, items in zip(rows, prices.SOURCE.call("by_title", asked)):
        for p in items:
            image = prices.picture(p)
            if image and same_name(p.get("name") or "", r["title"], r["number"]):
                out[r["id"]] = image
                break
    return out


def missing(con, series_id: int | None = None, every: bool = False, followed: bool = False) -> list[dict]:
    """Volumes without a cover. Unless asked for directly, ones that were not found wait a week."""
    since = "9999" if every or series_id is not None else (date.today() - timedelta(days=7)).isoformat()
    rows = con.execute(
        "SELECT v.id, v.series_id, v.isbn13, v.number_milli, v.title AS volume_title, s.title, s.media_type, s.status, "
        "s.total_volumes, s.author, s.source FROM volumes v JOIN series s ON s.id=v.series_id WHERE v.cover_file IS NULL "
        "AND coalesce(v.cover_checked,'')<=?1 AND (?2 IS NULL OR s.id=?2) "
        "AND (NOT ?3 OR s.auto_update=1) ORDER BY s.title, v.number_milli", (since, series_id, followed))
    return [{**dict(r), "number": None if repo.is_single(r) else domain.format_number(r["number_milli"])} for r in rows]
