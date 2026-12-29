"""Background work: daily database backup, volume list updates and cover lookups."""
import asyncio
import json
import logging
import threading
import time
from datetime import date

from .wiki import fold
from . import audio, books, covers, db, discover, pictures, prices, providers, repo

log = logging.getLogger("shelf.jobs")
_lock = threading.Lock()
_waiting: set[int] = set()  # series added while a lookup was already running
stopping = providers.stopping  # set when the app is closing, so long lookups give up at once
state = {"running": False, "done": 0, "total": 0, "updated": 0, "phase": "", "message": "", "missing": 0}


def sync_series(series_id: int, title: str, media: str, source: dict | None) -> dict:
    """Refresh one series from its linked list, or link it if exactly one list clearly matches.

    -> {"status": "applied" | "choose" | "none", ...}
    """
    if media == "audiobook":
        if not source or source.get("provider") != "audiosilo":
            return {"status": "none", "problems": ["No linked audiobook catalogue"]}
        guide = audio.CATALOG.call("guide", source["slug"])
        if not guide:
            return {"status": "none", "problems": ["The linked audiobook series was not found"]}
        with db.write() as con:
            return {"status": "applied", "report": audio.apply(con, series_id, guide, source, {})}
    discover.fill_author(series_id, title, media)
    with db.read() as con:
        region, isbns = repo.get_settings(con)["region"], repo.isbns_of(con, series_id)
    if source:
        found = discover.reload(source, isbns)
        if not found:
            return {"status": "none", "problems": ["Its volume list has moved. Use Find volumes to link it again."]}
        with db.write() as con:
            return {"status": "applied", "report": discover.apply(con, series_id, found, {**source, "media": found["media"]}, add_all=False)}
    candidates, problems = discover.find(title, media, region, auto=True, isbns=isbns)
    if candidates and candidates[0].get("best"):
        c = candidates[0]
        with db.write() as con:
            return {"status": "applied", "report": discover.apply(con, series_id, c, discover.source_of(c), add_all=True)}
    return {"status": "choose" if candidates else "none", "candidates": discover.offer(series_id, candidates),
            "problems": problems}


def _sync_all() -> tuple[int, list[str], str]:
    with db.read() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT id, title, media_type, source FROM series WHERE status != 'dropped' AND auto_update=1 "
            # Ordinary books are only followed once you link a list: a saga you put together yourself
            # must not be matched to something else with the same name.
            "AND (source IS NOT NULL OR (media_type NOT IN ('other','audiobook') AND NOT (total_volumes = 1 AND status = 'completed'))) "
            "ORDER BY title")]
    state.update(phase="Volume lists", done=0, total=len(rows))
    changes, unsure, problem = 0, [], ""
    for r in rows:
        if stopping.is_set():
            break
        try:
            out = sync_series(r["id"], r["title"], r["media_type"], json.loads(r["source"]) if r["source"] else None)
        except (providers.Unavailable, repo.NotFound, ValueError, repo.Conflict) as e:
            out = {"status": "none", "problems": [str(e)]}
        if out["status"] == "applied":
            changes += sum(out["report"].values())
        elif out["problems"]:
            problem = out["problems"][0]
        else:
            unsure.append(r["title"])
        state["done"] += 1
        time.sleep(0.5)
    return changes, unsure, problem


def update_all(every: bool = False) -> None:
    """Volume lists first, then covers and dates still missing. Prices are only checked when someone asks.

    Series left out of automatic updates are skipped; their own buttons still work.
    every: also look again for covers that were not found in the past week.
    """
    if not _lock.acquire(blocking=False):
        return
    try:
        state.update(running=True, done=0, total=0, updated=0, message="")
        audio.CATALOG.pace.updating.on = True
        discover.WIKIPEDIA.pace.updating.on = True
        try:
            changes, unsure, problem = _sync_all()
        finally:
            audio.CATALOG.pace.updating.on = False
            discover.WIKIPEDIA.pace.updating.on = False
        parts = [f"{changes} volume details added or updated" if changes else "Volume lists are up to date"]
        if problem:
            parts = [f"{changes} volume details updated", problem]
        if unsure:
            shown = ", ".join(unsure[:3]) + (f" and {len(unsure) - 3} more" if len(unsure) > 3 else "")
            parts.append(f"Not matched: {shown}. Open the series and use Find volumes")
        _covers(every=every, followed=True)
        state["message"] = ". ".join(p for p in [*parts, state["message"]] if p)
    except Exception:
        log.exception("update failed")
        state["message"] = "The update stopped because of an error. See the container log."
    finally:
        state["running"] = False
        _lock.release()
    _run_waiting()


audio_progress = {"running": False, "done": 0, "total": 0, "message": ""}


def start_audio_refresh():
    """Reserve the shared worker before reporting that this refresh started."""
    if state["running"] or not _lock.acquire(blocking=False):
        return False
    state.update(running=True, done=0, total=0, updated=0, phase="Audiobooks", message="")
    audio_progress.update(running=True, done=0, total=0, message="")
    return True


def refresh_audio():
    """Only active linked recordings. Keep progress separate from the per-series cover work."""
    message = "Audiobook refresh interrupted. Try again."
    try:
        with db.read() as con:
            rows = con.execute("SELECT id, title FROM series WHERE media_type='audiobook' "
                               "AND source IS NOT NULL AND status!='dropped' AND auto_update=1 "
                               "ORDER BY title COLLATE NOCASE").fetchall()
        audio_progress["total"] = len(rows)
        failed, added, dates = [], 0, 0
        for row in rows:
            if stopping.is_set():
                return
            sid = row["id"]
            try:
                with db.read() as con:
                    current = con.execute("SELECT source FROM series WHERE id=? AND media_type='audiobook' "
                                          "AND status!='dropped' AND auto_update=1", (sid,)).fetchone()
                if not current or not current["source"]:
                    continue
                state.update(phase="Audiobooks", total=len(rows), done=audio_progress["done"])
                result = sync_series(sid, row["title"], "audiobook", json.loads(current["source"]))
                if result["status"] != "applied":
                    failed.append(row["title"])
                    continue
                added += result["report"]["added"]
                dates += result["report"]["dates"]
                _covers(sid, followed=True)
            except (providers.Unavailable, repo.NotFound, repo.Conflict, ValueError):
                failed.append(row["title"])
            except Exception:
                log.exception("audiobook refresh failed for series %s", sid)
                failed.append(row["title"])
            finally:
                audio_progress["done"] += 1
                stopping.wait(0.5)
        message = f"Checked {len(rows)} series. {added} new recordings, {dates} dates updated."
        if failed:
            message += f" Failed ({len(failed)}): " + ", ".join(failed[:3])
    finally:
        audio_progress.update(running=False, message=message)
        state.update(running=False, message=message)
        _lock.release()
        _run_waiting()


def top_up_covers(series_id: int | None) -> None:
    """Covers and missing dates for one series, or for everything with None."""
    _waiting.add(series_id or 0)
    _run_waiting()


def _run_waiting() -> None:
    while _waiting and not stopping.is_set():
        if not _lock.acquire(blocking=False):
            return  # whoever holds it calls this again when done
        try:
            sid = _waiting.pop() or None
            state.update(running=True, done=0, total=0, updated=0, message="")
            _covers(sid)
        except KeyError:
            pass
        except Exception:
            log.exception("lookup failed")
        finally:
            state["running"] = False
            _lock.release()


def _attach(volume_id: int, url: str | None) -> bool:
    """Download a picture for a volume that has none."""
    if not url or stopping.is_set():
        return False
    try:
        name = covers.fetch(url)
    except ValueError as e:
        log.info("cover not saved from %s: %s", url, e)
        return False
    with db.write() as con:
        done = con.execute("UPDATE volumes SET cover_file=? WHERE id=? AND cover_file IS NULL", (name, volume_id)).rowcount
    state["updated"] += done
    return bool(done)


def _prices(rows: list[dict], where: str) -> str:
    """Ask the shop about these volumes, saving as it goes. -> a problem to report, or ''"""
    state.update(phase="Prices", done=0, total=len(rows))
    problem = ""
    for i in range(0, len(rows), prices.BATCH):
        if stopping.is_set():
            break
        batch = rows[i:i + prices.BATCH]
        offers, unsure, trouble = prices.look_up(batch, where)
        problem = problem or trouble
        prices.save([r for r in batch if r["isbn13"] not in unsure], offers)
        if trouble and not offers:
            break
        for r in batch:
            if not r["cover_file"]:
                _attach(r["id"], (offers.get(r["isbn13"]) or {}).get("cover_url"))
        state["done"] += len(batch)
        time.sleep(0.5)
    return problem


def check_prices() -> None:
    """Every book still wanted, when the button is pressed."""
    if not _lock.acquire(blocking=False):
        return
    try:
        state.update(running=True, done=0, total=0, updated=0, message="")
        with db.read() as con:
            rows, where = prices.due(con), repo.get_settings(con)["prices_from"]
        problem = _prices(rows, where)
        with db.read() as con:
            found = sum(con.execute("SELECT count(*) FROM volumes WHERE id=? AND shop_price IS NOT NULL", (r["id"],)).fetchone()[0] for r in rows)
        parts = [f"Prices found for {found} of {len(rows)} books" if rows else "No wanted books with an ISBN", problem]
        state["message"] = ". ".join(p for p in parts if p)
    except Exception:
        log.exception("price check failed")
        state["message"] = "The price check stopped because of an error. See the log."
    finally:
        state["running"] = False
        _lock.release()
    _run_waiting()


def _covers_by_isbn(rows: list[dict], where: str, problems: dict, unsure: set) -> None:
    """The shops that give prices also have pictures. Only the picture is kept here."""
    rows = [r for r in rows if r["isbn13"]]
    state.update(phase="Covers", done=0, total=len(rows))
    for i in range(0, len(rows), prices.BATCH):
        if stopping.is_set():
            return
        batch = rows[i:i + prices.BATCH]
        offers, missed, problem = prices.look_up(batch, where)
        unsure |= {r["id"] for r in batch if r["isbn13"] in missed}
        for r in batch:
            _attach(r["id"], (offers.get(r["isbn13"]) or {}).get("cover_url"))
        if problem:
            problems[problem] = None
            if not offers:
                unsure |= {r["id"] for r in rows[i:]}
                return
        state["done"] += len(batch)
        time.sleep(0.5)


def _without_cover(rows: list[dict]) -> list[dict]:
    with db.read() as con:
        return [r for r in rows if con.execute("SELECT 1 FROM volumes WHERE id=? AND cover_file IS NULL", (r["id"],)).fetchone()]


def _covers(series_id: int | None = None, every: bool = False, followed: bool = False) -> None:
    """Find missing covers, then blank dates. Reports into state["message"].

    followed: only series that are updated automatically.
    """
    with db.read() as con:
        rows, settings = pictures.missing(con, series_id, every, followed), repo.get_settings(con)
    problems: dict[str, None] = {}
    unsure: set[int] = set()  # volumes some source could not be asked about
    _covers_by_isbn(rows, settings["prices_from"], problems, unsure)
    if settings["region"] == "PL":
        _covers_by_title(_without_cover(rows), problems, unsure)
    unsure |= _top_up(500, series_id, problems, {r["id"] for r in rows}, followed)
    audio_rows = [r for r in rows if r["media_type"] == "audiobook"]
    if audio_rows:
        _audio_covers(_without_cover(audio_rows), problems, unsure)
    try:
        audio.CATALOG.pace.updating.on = followed
        audio.fill_audible_links(series_id, followed)
    except providers.Unavailable as e:
        problems[str(e)] = None  # Search links remain available when the catalogue is down.
    finally:
        audio.CATALOG.pace.updating.on = False
    if stopping.is_set():
        return
    with db.write() as con:
        con.executemany("UPDATE volumes SET cover_checked=? WHERE id=? AND cover_file IS NULL",
                        [(date.today().isoformat(), r["id"]) for r in rows if r["id"] not in unsure])
        still = [r["id"] for r in rows if con.execute("SELECT 1 FROM volumes WHERE id=? AND cover_file IS NULL", (r["id"],)).fetchone()]
    state["missing"] = len(still)
    parts = [f"Covers and dates added: {state['updated']}" if state["updated"] else "", f"Still without a cover: {len(still)}" if still else "",
             "; ".join(problems)]
    state["message"] = ". ".join(p for p in parts if p)


def _audio_covers(rows, problems, unsure):
    """Use catalogue artwork without borrowing a print release date, ISBN or price."""
    state.update(phase="Audiobook covers", done=0, total=len(rows))
    guides = {}
    for r in rows:
        if stopping.is_set():
            return
        sid = r["series_id"]
        if sid not in guides:
            source = json.loads(r["source"] or "null") or {}
            art = source.get("artwork", {})
            if source.get("provider") == "audiosilo" and "artwork" not in source:
                # Libraries linked before Shelf kept artwork. Fetch once per series.
                try:
                    guide = audio.CATALOG.call("guide", source["slug"])
                    art = audio.artwork(guide) if guide else {}
                except providers.Unavailable as e:
                    problems[str(e)] = None
                    unsure.update(x["id"] for x in rows if x["series_id"] == sid)
            guides[sid] = source, art
        source, art = guides[sid]
        url = audio.cover_for(r, source, art)
        state["done"] += 1
        if url:
            saved = _attach(r["id"], url)
            stopping.wait(0.35)
            if saved:
                continue
            unsure.add(r["id"])
            problems["An audiobook image could not be downloaded"] = None
        # Only a named work with a matching author is safe for a book-art fallback.
        title = r["volume_title"] or (r["title"] if repo.is_single(r) else "")
        author = sorted(fold(r["author"]).split())
        if not title or not author or r["isbn13"] or stopping.is_set():
            continue
        try:
            matches = books.OPEN_LIBRARY.call("books", ("title", title))
            for book in matches:
                if (book.get("cover_url") and fold(book["title"]) == fold(title)
                        and sorted(fold(book["author"]).split()) == author):
                    if not _attach(r["id"], book["cover_url"] + "?default=false"):
                        unsure.add(r["id"])
                        problems["A book cover could not be downloaded"] = None
                    break
        except providers.Unavailable as e:
            problems[str(e)] = None
            unsure.add(r["id"])
        stopping.wait(1.1)


def _covers_by_title(rows: list[dict], problems: dict, unsure: set) -> None:
    groups: dict[int, list[dict]] = {}
    for r in rows:
        if r["media_type"] != "audiobook":  # a title alone cannot identify an audio edition
            groups.setdefault(r["series_id"], []).append(r)
    state.update(phase="Covers", done=0, total=len(rows))
    left = []
    for group in groups.values():
        if stopping.is_set():
            return
        s, sure = group[0], True
        if s["media_type"] != "other":
            source = json.loads(s["source"]) if s["source"] else {}
            titles = list({pictures.squash(t): t for t in (s["title"], source.get("name"), source.get("base")) if t}.values())
            try:
                found, sure = pictures.from_yatta(titles, s["media_type"], group)
                for vid, url in found.items():
                    _attach(vid, url)
                    time.sleep(0.2)
            except providers.Unavailable as e:
                problems[str(e)], sure = None, False
                unsure |= {r["id"] for r in group}
            time.sleep(0.5)
        if sure:
            # An ordinary book in a saga is known by its own title. Imports are found by ISBN or not at all.
            left += [{**r, "title": r["volume_title"], "number": None} if r["media_type"] == "other" and r["volume_title"] else r
                     for r in group if not r["isbn13"] or r["isbn13"].startswith("97883")]
        state["done"] += len(group)
    left = _without_cover(left)
    for i in range(0, len(left), prices.BATCH):
        if stopping.is_set():
            return
        try:
            for vid, url in pictures.from_shop(left[i:i + prices.BATCH]).items():
                _attach(vid, url)
        except providers.Unavailable as e:
            problems[str(e)] = None
            unsure |= {r["id"] for r in left[i:]}
            return
        time.sleep(0.5)


def _top_up(limit: int, series_id: int | None, problems: dict, wanted: set[int], followed: bool) -> set[int]:
    """Fill missing details and refresh upcoming audio dates from ISBNs. Never changes a value you entered.

    -> volumes that not every source could be asked about.
    """
    with db.read() as con:
        rows = [dict(r) for r in con.execute("""
            WITH candidates AS (
                SELECT v.id, v.isbn13, v.cover_file, v.release_date, v.updated_at,
                       (?2 AND s.media_type='audiobook' AND v.status IN ('wishlist','preorder')
                        AND (v.release_date IS NULL OR (v.release_date=v.auto_date AND v.release_date>=?3))) AS refresh_audio
                FROM volumes v JOIN series s ON s.id=v.series_id
                WHERE v.isbn13 IS NOT NULL AND (?1 IS NULL OR v.series_id=?1)
                  AND (NOT ?2 OR s.auto_update=1)
            )
            SELECT * FROM candidates WHERE cover_file IS NULL OR release_date IS NULL OR refresh_audio
            ORDER BY cover_file IS NOT NULL, updated_at
        """, (series_id, followed, date.today().isoformat()))]
    rows = [r for r in rows if r["cover_file"] or r["id"] in wanted or r["refresh_audio"]]
    unsure, rows = {r["id"] for r in rows[limit:]}, rows[:limit]
    state.update(phase="Covers and dates", done=0, total=len(rows))
    for i, r in enumerate(rows):
        if stopping.is_set():
            break
        answer = providers.lookup_isbn(r["isbn13"])
        problems.update(dict.fromkeys(answer["problems"]))
        if answer["problems"]:
            unsure.add(r["id"])
        if not answer["answered"]:  # nobody is reachable, so stop here and try the rest another day
            return unsure | {x["id"] for x in rows[i:]}
        got = answer["result"]
        with db.write() as con:
            # Conditions are re-checked here in case the volume was edited meanwhile.
            state["updated"] += con.execute(
                "UPDATE volumes SET release_date=?1, auto_date=?1 WHERE id=?2 AND isbn13=?3 AND ?1 IS NOT NULL "
                "AND (release_date IS NULL OR (?4 AND release_date=auto_date AND release_date<>?1 "
                "AND series_id IN (SELECT id FROM series WHERE media_type='audiobook' AND auto_update=1)))",
                (got.get("release_date"), r["id"], r["isbn13"], r["refresh_audio"])).rowcount
            con.execute(f"UPDATE volumes SET {repo.TOUCH} WHERE id=?", (r["id"],))
        if not r["cover_file"]:
            _attach(r["id"], got.get("cover_url"))
        state["done"] += 1
        time.sleep(0.5)
    return unsure


def _housekeeping() -> bool:
    db.daily_backup()
    with db.write() as con:  # holds the write lock so a cover being attached is not pruned
        covers.prune(repo.covers_in_use(con))
        return repo.get_settings(con)["auto_lookup"]


def _daily_update() -> None:
    """At most once a day, however often the app is opened. An interrupted run is tried again next time."""
    today = date.today().isoformat()
    with db.read() as con:
        row = con.execute("SELECT value FROM settings WHERE key='last_update'").fetchone()
    if row and json.loads(row["value"]) == today:
        return
    update_all()
    if not stopping.is_set():
        with db.write() as con:
            con.execute("INSERT OR REPLACE INTO settings VALUES ('last_update',?)", (json.dumps(today),))


async def loop() -> None:
    while True:
        try:
            if await asyncio.to_thread(_housekeeping):
                await asyncio.to_thread(_daily_update)
        except Exception:
            log.exception("housekeeping failed")
        await asyncio.sleep(3600)
