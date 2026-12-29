"""AudioSilo Meta series search and recording-specific release tracking."""
import csv
import io
import json
import re
import secrets
import threading
import time
from datetime import date, timedelta
from urllib.parse import urlencode, unquote, urlsplit

from . import db, domain, providers, repo
from .wiki import fold

BASE = "https://meta.audiosilo.app/api/v1/series/"
SLUG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,199}")
_lock = threading.Lock()
_offers = {}


def audible_input(value):
    """Read only the human-readable series name and ASIN, never fetch a supplied URL."""
    value = value.strip()
    if not re.match(r"^(?:https?://|www\.)", value, re.I):
        return value, None
    parsed = urlsplit(value if "://" in value else "https://" + value)
    match = re.fullmatch(r"/series/([^/]+)/([A-Za-z0-9]{10})/?", parsed.path)
    if not match or parsed.hostname not in {"audible.co.uk", "www.audible.co.uk", "audible.com", "www.audible.com"}:
        raise ValueError("Use a full Audible UK or US series link, or enter the series name")
    name = re.sub(r"-Audiobooks?$", "", unquote(match[1]), flags=re.I).replace("-", " ").strip()
    return name, f"https://{parsed.hostname}/series/x/{match[2].upper()}"


def subscriptions(text):
    """Read the other tracker's subscription export locally. No guessed book numbers."""
    if not isinstance(text, str) or len(text) > 1000000:
        raise ValueError("Choose a subscriptions CSV under 1 MB")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    out = []
    try:
        if reader.fieldnames != ["Series", "Status", "URL", "Latest Released", "Next Book", "Next Release Date"]:
            raise ValueError("Choose audiobook-subscriptions.csv from Audiobook Series Tracker")
        for row in reader:
            name = (row["Series"] or "").strip()
            if not name:
                continue
            if len(out) >= 1000:
                raise ValueError("Choose at most 1,000 subscriptions at once")
            try:
                _, url = audible_input(row["URL"] or "")
            except ValueError:
                url = None
            out.append({"name": name[:200], "url": url, "ended": row["Status"] == "Ended",
                        "latest": row["Latest Released"], "next": row["Next Book"],
                        "date": release_date(row["Next Release Date"])})
    except csv.Error as e:
        raise ValueError("Invalid subscription CSV") from e
    return out


def release_date(value):
    return None if value == "2200-01-01" else providers.full_date(value)


def names(people):
    return ", ".join(p["name"] for p in people or [] if p.get("name"))[:300]


class AudioSilo(providers.Provider):
    name = "AudioSilo Meta"
    pace = providers.Pace(30, 12)

    def search(self, text):
        self.pace.wait()
        data = providers.http_json(BASE + "search?" + urlencode({"q": text, "limit": 50}))
        if not data["results"]:
            # A listener may know the title of one book but not its series.
            providers.stopping.wait(0.5)
            self.pace.wait()
            works = providers.http_json(BASE.removesuffix("series/") + "works/search?" + urlencode({"q": text, "limit": 30}))
            matches = {}
            for work in works["results"]:
                series = work.get("series")
                if series and SLUG.fullmatch(series["id"]):
                    matches.setdefault(series["id"], {"id": series["id"], "name": series["name"],
                                                       "language": work.get("language"), "via": work["title"]})
            return list(matches.values())
        return [{"id": r["id"], "name": r["name"], "language": r.get("language"),
                 "count": r.get("works"), "ordering": r.get("ordering")}
                for r in data["results"] if SLUG.fullmatch(r["id"])]

    def guide(self, slug):
        if not SLUG.fullmatch(slug):
            raise ValueError("Invalid series")
        rows, skipped, positions = [], 0, set()
        for offset in range(0, 500, 100):
            self.pace.wait()
            page = providers.http_json(BASE + slug + f"/listening-guide?limit=100&offset={offset}")
            if page["works_total"] > 500:
                raise providers.Unavailable("This series exceeds the 500-volume limit. Choose a shorter series.")
            for entry in page["entries"]:
                work = entry["work"]
                try:
                    n = domain.parse_number(entry["position"])
                except ValueError:
                    skipped += 1
                    continue
                # The guide orders recordings by narrator continuity. Never use a print date.
                recordings = [r for r in entry["recordings"] if not r.get("language") or not work.get("language")
                              or r["language"].split("-")[0] == work["language"].split("-")[0]]
                if not recordings or n in positions:
                    skipped += 1
                    continue
                # Prefer a dated, unabridged recording. Keep the guide order for ties.
                recordings.sort(key=lambda r: (not release_date(r.get("release_date")), r.get("abridgement") == "abridged"))
                positions.add(n)
                rows.append({"number": domain.format_number(n), "work": work["id"], "title": work["title"][:300],
                             "cover_url": work.get("cover_url"),
                             "versions": [{"id": r["id"], "narrator": names(r.get("narrators")),
                                           "release_date": release_date(r.get("release_date")),
                                           "edition": r.get("abridgement")} for r in recordings]})
            if offset + len(page["entries"]) >= page["works_total"]:
                break
            if len(page["entries"]) != 100:
                raise providers.Unavailable("Incomplete audiobook list. Try again later.")
            providers.stopping.wait(0.5)
        return {"id": slug, "name": page["name"][:300], "author": names(page.get("authors")),
                "language": page.get("language"), "rows": rows, "skipped": skipped}


CATALOG = AudioSilo()


class RecordingDetails(providers.Provider):
    name = "AudioSilo recording details"

    def uk_asin(self, binding):
        work, rid = binding
        if not SLUG.fullmatch(work):
            return None
        CATALOG.pace.wait()
        data = providers.http_json(BASE.removesuffix("series/") + "works/" + work)
        for recording in data.get("recordings") or []:
            if recording.get("id") != rid:
                continue
            for item in recording.get("asin") or []:
                asin = str(item.get("asin") or "").upper()
                if str(item.get("region")).lower() in ("uk", "gb") and re.fullmatch("[A-Z0-9]{10}", asin):
                    return asin
        return None


DETAILS = RecordingDetails()


def fill_audible_links(series_id, followed, limit=10):
    """Resolve a small batch outside write transactions, with upcoming recordings first."""
    with db.read() as con:
        series = {s["id"]: json.loads(s["source"]) for s in con.execute(
            "SELECT id,source FROM series WHERE media_type='audiobook' AND source IS NOT NULL "
            "AND (? IS NULL OR id=?) AND (NOT ? OR (auto_update=1 AND status!='dropped'))",
            (series_id, series_id, followed))}
        if not series:
            return
        rows = con.execute(
            "SELECT id,series_id,number_milli,narrator,store_urls FROM volumes WHERE asin IS NULL "
            "AND format='digital' AND (? IS NULL OR series_id=?) "
            "ORDER BY status='owned', release_date>=date('now') DESC, release_date, number_milli DESC",
            (series_id, series_id)).fetchall()
    since = (date.today() - timedelta(days=7)).isoformat()

    def last_check(row):
        source = series.get(row["series_id"], {})
        return source.get("asin_checked", {}).get(domain.format_number(row["number_milli"]), "")

    # Never let repeated misses at the front of a large collection starve later titles.
    for row in sorted(rows, key=last_check):
        if not limit or providers.stopping.is_set():
            return
        sid = row["series_id"]
        source = series.get(sid)
        if not source or source.get("provider") != "audiosilo":
            continue
        number = domain.format_number(row["number_milli"])
        binding = source["recordings"].get(number)
        if not binding or binding[2] != row["id"] or json.loads(row["store_urls"]).get("audible-uk"):
            continue
        if last_check(row) > since:
            continue
        limit -= 1
        asin = DETAILS.call("uk_asin", binding[:2])
        with db.write() as con:
            current = con.execute("SELECT source FROM series WHERE id=?", (sid,)).fetchone()
            live = json.loads(current["source"]) if current and current["source"] else {}
            if live.get("recordings", {}).get(number) != binding:
                continue
            if asin:
                con.execute("UPDATE volumes SET asin=? WHERE id=? AND series_id=? AND number_milli=? "
                            "AND format='digital' AND asin IS NULL AND narrator=? AND store_urls=?",
                            (asin, row["id"], sid, row["number_milli"], row["narrator"], row["store_urls"]))
            else:
                live.setdefault("asin_checked", {})[number] = date.today().isoformat()
                con.execute("UPDATE series SET source=? WHERE id=?", (json.dumps(live), sid))
        providers.stopping.wait(0.5)


def search(query):
    title, _ = audible_input(query)
    text = " ".join(title.split())[:200]
    if len(text) < 2 or re.fullmatch(r"B0[A-Za-z0-9]{8}", text):
        raise ValueError("Enter a series name, book title or full Audible series link")
    results = CATALOG.call("search", text)
    with db.read() as con:
        preferred = "pl" if repo.get_settings(con)["region"] == "PL" else "en"
    return sorted(results, key=lambda r: (r["name"].casefold() != text.casefold(), r["language"] != preferred))


def preview(slug):
    if not SLUG.fullmatch(slug):
        raise ValueError("Choose a series")
    guide = CATALOG.call("guide", slug)
    if not guide:
        raise ValueError("This series is no longer available")
    token = secrets.token_urlsafe(16)
    with _lock:
        while len(_offers) >= 32:
            _offers.pop(next(iter(_offers)))
        _offers[token] = (time.monotonic(), guide)
    return {**guide, "token": token}


def track(con, token, choices, target=None, audible_url=None):
    with _lock:
        created, guide = _offers.get(str(token), (0, None))
    if not guide or time.monotonic() - created > 1800:
        raise ValueError("Preview this series again before tracking it")
    if not isinstance(choices, dict) or not guide["rows"]:
        raise ValueError("Choose a series with numbered recordings")
    for row in con.execute("SELECT source FROM series WHERE media_type='audiobook' AND source IS NOT NULL"):
        if json.loads(row["source"]).get("slug") == guide["id"]:
            raise repo.Conflict("This audiobook series is already linked")
    if target is not None:
        if type(target) is not int:
            raise ValueError("Choose an audiobook series")
        existing = repo.get_series(con, target)
        if existing["single"] or existing["media_type"] != "audiobook" or existing["source"]:
            raise repo.Conflict("Select an unlinked audiobook series")
        sid = target
    else:
        sid = repo.save_series(con, {"title": guide["name"], "media_type": "audiobook", "author": guide["author"]})
    url = audible_input(audible_url)[1] if isinstance(audible_url, str) else None
    apply(con, sid, guide, None, choices, url=url)
    return repo.get_series(con, sid)


def artwork(guide):
    """Keep work identity alongside each catalogue link, separate from recording metadata."""
    return {r["number"]: [r["work"], r["title"], r["cover_url"]] for r in guide["rows"]
            if isinstance(r.get("cover_url"), str) and r["cover_url"].startswith("https://")}


def cover_for(row, source, art):
    number = domain.format_number(row["number_milli"])
    item = art.get(number)
    if not item:
        return None
    work, title, url = item
    saved = source["recordings"].get(number)
    if saved:
        if saved[0] != work or saved[2] != row["id"]:
            return None
    elif not row["volume_title"] and not row["isbn13"]:
        # A numbered entry already in the series when the user linked this guide.
        return url
    if not row["volume_title"] or fold(title) != fold(row["volume_title"]):
        return None
    return url


def apply(con, sid, guide, previous, choices, *, url=None, manual=False):
    series = con.execute("SELECT media_type, source, auto_update FROM series WHERE id=?", (sid,)).fetchone()
    if not series or series["media_type"] != "audiobook" or json.loads(series["source"] or "null") != previous:
        raise repo.NotFound("The series link changed during this update")
    report = {"added": 0, "dates": 0}
    if previous and not manual and not series["auto_update"]:
        return report
    seen = dict((previous or {}).get("recordings", {}))
    known = {v[0] for v in seen.values()}
    changes = []
    for row in guide["rows"]:
        number, work = row["number"], row["work"]
        n = domain.parse_number(number)
        old = seen.get(number)
        if old and old[0] != work:
            continue
        rid = old[1] if old else choices.get(number, row["versions"][0]["id"])
        recording = next((r for r in row["versions"] if r["id"] == rid), None)
        if not recording:
            if old:
                continue  # never substitute another narrator on a refresh
            raise ValueError("Choose a recording from the preview")
        release = recording["release_date"]
        if old:
            # Deleted or moved volumes stay that way. Manual dates always win.
            if release:
                changed = con.execute(
                    "UPDATE volumes SET release_date=?1, auto_date=?1 WHERE id=?2 AND series_id=?3 "
                    "AND number_milli=?4 AND format='digital' AND isbn13 IS NULL "
                    "AND (release_date IS NULL OR (release_date=auto_date AND release_date<>?1))",
                    (release, old[2], sid, n)).rowcount
                if changed:
                    report["dates"] += 1
                    changes.append(f"Vol. {number} date updated to {release}")
            continue
        if work in known or con.execute("SELECT 1 FROM volumes WHERE series_id=? AND number_milli=?", (sid, n)).fetchone():
            continue
        vid = repo.save_volume(con, {"series_id": sid, "number_milli": n, "title": row["title"],
                                    "format": "digital", "narrator": recording["narrator"],
                                    "status": "wishlist", "release_date": release})
        con.execute("UPDATE volumes SET auto_date=? WHERE id=?", (release, vid))
        seen[number] = [work, rid, vid]
        known.add(work)
        report["added"] += 1
        if previous:
            changes.append(f"New vol. {number} - {row['title']}")
    art = artwork(guide)
    # A new catalogue image should be tried immediately even after a recent miss.
    for number, image in art.items():
        if image != (previous or {}).get("artwork", {}).get(number):
            con.execute("UPDATE volumes SET cover_checked=NULL WHERE series_id=? AND number_milli=? AND cover_file IS NULL",
                        (sid, domain.parse_number(number)))
    source = {"asin_checked": (previous or {}).get("asin_checked", {}), "artwork": art, "provider": "audiosilo", "name": guide["name"], "slug": guide["id"], "pages": [],
              "recordings": seen, "checked": date.today().isoformat(),
              "audible": (previous or {}).get("audible") or url,
              "changes": (changes + (previous or {}).get("changes", []))[:10]}
    con.execute("UPDATE series SET source=? WHERE id=?", (json.dumps(source), sid))
    return report
