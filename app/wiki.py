"""Reads English volume lists (number, ISBN, release date) from Wikipedia wikitext.

Volume lists there use {{Graphic novel list}} for manga and light novels alike.
This module is pure parsing; discover.py does the fetching and matching.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from . import domain

LIST = re.compile(r"\{\{\s*Graphic[ _]novel[ _]list\s*(/\s*header|/\s*footer)?\s*(?=[|}<\n])", re.I)
HEADING = re.compile(r"^(={2,6})\s*(.*?)\s*\1\s*$", re.M)
TRANSCLUDE = re.compile(r"\{\{:\s*([^{}|#]+?)\s*\}\}")
# Headings that only say "here is a list", so the real name is further up.
GENERIC = re.compile(
    r"(volumes?|chapters?|volume list|list of volumes|light novels?|novels?|manga|media|publication( history)?|"
    r"print|books?|releases?|main (series|story|novels?)|original (series|manga|novels?)|series|"
    r"(volumes?|chapters?) \d.*|english.*|tankobon.*|web novels?|webtoon|manhwa|(first|second|new) edition)")
ENGLISH_ISBN = re.compile(r"(978[01]|9798)")


@dataclass
class Group:
    page: str
    name: str            # specific heading, or "" when only generic headings apply
    media: str | None    # light_novel, manga or None
    volumes: dict = field(default_factory=dict)  # number_milli -> {isbn13, release_date}
    part: int = 0        # 0 for the first list under a heading, 1 for the next one that restarts at vol. 1


def fold(text: str) -> str:
    import unicodedata
    text = unicodedata.normalize("NFKD", text.replace("×", "x").replace("&", " and ").replace("ł", "l").replace("Ł", "L"))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"['’`]", "", text)
    return " ".join(re.sub(r"[^\w]+|_", " ", text).split())


def clean(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<ref[^>]*/>", "", text, flags=re.I)
    return re.sub(r"<ref\b.*?</ref>", "", text, flags=re.S | re.I)


def plain(text: str) -> str:
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\{\{[^{}|]*\|(?:[^{}|]*\|)*([^{}|]*)\}\}", r"\1", text)
    return re.sub(r"'{2,}|<[^>]+>", "", text).strip()


def params(text: str, start: int) -> dict:
    """Top-level parameters of the template opening at text[start:]."""
    curly = square = 0
    i, last, parts = start, start, []
    while i < len(text):
        two = text[i:i + 2]
        if two == "{{":
            curly += 1
            i += 2
        elif two == "}}":
            curly -= 1
            if not curly:
                break
            i += 2
        elif two in ("[[", "]]"):
            square = max(0, square + (1 if two == "[[" else -1))
            i += 2
        else:
            if text[i] == "|" and curly == 1 and not square:
                parts.append(text[last:i])
                last = i + 1
            i += 1
    parts.append(text[last:i])
    pairs = (p.split("=", 1) for p in parts[1:] if "=" in p)
    return {k.strip().lower(): v.strip() for k, v in pairs}


def _one_date(text: str) -> str | None:
    m = re.search(r"\{\{\s*start date[^|]*\|(\d{4})\|(\d{1,2})\|(\d{1,2})", text, re.I)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        except ValueError:
            return None
    for pattern, formats in ((r"[A-Z][a-z]+\.? \d{1,2}, ?\d{4}", ("%B %d, %Y", "%b %d, %Y")),
                             (r"\d{1,2} [A-Z][a-z]+ \d{4}", ("%d %B %Y", "%d %b %Y")),
                             (r"\d{4}-\d{2}-\d{2}", ("%Y-%m-%d",))):
        m = re.search(pattern, text)
        for fmt in formats if m else ():
            try:
                return datetime.strptime(re.sub(r",(?=\d)", ", ", m[0].replace(".", "")), fmt).date().isoformat()
            except ValueError:
                pass
    return None


def print_date(text: str) -> str | None:
    """'Feb 7, 2019 (digital)<br />May 7, 2019 (physical)' -> the date the print book came out."""
    lines = [(ln, _one_date(ln)) for ln in re.split(r"<br\s*/?>|\n", text, flags=re.I)]
    lines = [(ln.lower(), d) for ln, d in lines if d]
    for ln, d in lines:
        if re.search(r"physical|print|paperback|hardcover", ln):
            return d
    return next((d for ln, d in lines if not re.search(r"digital|e-?book|kindle", ln)), None)


def _isbn(text: str) -> str | None:
    for raw in re.findall(r"(?:97[89][-\s–]?)?(?:\d[-\s–]?){9}[\dXx]", text or ""):
        s = domain.clean_isbn(raw)
        if domain.valid13(s):
            return s
        if domain.valid10(s):
            return domain.to13(s)
    return None


def _volume(p: dict) -> tuple[int, dict] | None:
    m = re.fullmatch(r"0*(\d{1,4}(?:\.\d{1,3})?)", plain(p.get("volumenumber", "")))
    if not m:
        return None
    isbn = _isbn(p.get("licensedisbn", ""))
    released = print_date(p.get("licensedreldate", ""))
    if not isbn and not released:
        # Series first published in English use the plain fields.
        own = _isbn(p.get("isbn", ""))
        if own and ENGLISH_ISBN.match(own):
            isbn, released = own, print_date(p.get("reldate", ""))
    if not isbn and not released:
        return None  # not licensed in English yet
    return domain.parse_number(m[1]), {"isbn13": isbn, "release_date": released}


def _media(text: str) -> str | None:
    t = text.lower()
    if "light novel" in t or re.search(r"\bnovels?\b", t):
        return "light_novel"
    return "manga" if re.search(r"\b(manga|chapters|tank[oō]bon|webtoon|manhwa)\b", t) else None


def base_title(page: str) -> str:
    """'List of One Piece chapters (1–186)' -> 'One Piece'"""
    t = re.sub(r"\s*\([^()]*\)\s*$", "", page)
    m = re.fullmatch(r"Lists? of (.+?)(?: (?:manga|light novel|novel))?(?: (?:volumes|chapters|novels|light novels|media|books))",
                     t)
    return m[1] if m else t


def parse(page: str, text: str) -> list[Group]:
    text = clean(text)
    events = [(m.start(), "h", m) for m in HEADING.finditer(text)] + [(m.start(), "t", m) for m in LIST.finditer(text)]
    path: list[tuple[int, str]] = []
    groups: list[Group] = []
    current: Group | None = None
    fresh = True  # the next volume may start a new list
    for pos, kind, m in sorted(events, key=lambda e: e[0]):
        if kind == "h":
            level = len(m[1])
            path = [p for p in path if p[0] < level] + [(level, plain(m[2]))]
            fresh = True
            continue
        if m[1]:
            fresh = True
            continue
        found = _volume(params(text, pos))
        if not found:
            continue
        number, info = found
        if fresh or (current and number in current.volumes):
            names = [p[1] for p in reversed(path)]
            name = next((n for n in names if not GENERIC.fullmatch(fold(n))), "")
            media = next((x for x in map(_media, names) if x), None) or _media(page)
            same = [g for g in groups if (g.name, g.media) == (name, media)]
            if same and number > max(same[-1].volumes):
                current = same[-1]  # one list split under several headings
            else:
                current = Group(page, name, media, part=len(same))
                groups.append(current)
            fresh = False
        current.volumes[number] = info
    return groups
