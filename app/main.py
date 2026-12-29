"""HTTP layer: routing, auth, error shapes and static files."""
import asyncio
import contextlib
import io
import json
import logging
import mimetypes
import tempfile
import time
import webbrowser
import sys
import os
import zipfile
from datetime import date
from pathlib import Path

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import audio, auth, books, config, covers, db, discover, domain, grouping, jobs, links, prices, providers, repo, seed, stats, transfer

log = logging.getLogger("shelf")

# Windows takes these from the registry, where .js is often wrong, and browsers then refuse to run the app.
for _type, _ext in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"), ("text/html", ".html"),
                    ("application/manifest+json", ".webmanifest"), ("image/png", ".png")):
    mimetypes.add_type(_type, _ext)


class ApiError(Exception):
    def __init__(self, status: int, message: str, **extra):
        self.status, self.body = status, {"error": message, **extra}


def endpoint(fn):
    """Wrap fn(request, body) -> data. Runs in a worker thread and maps errors to JSON."""
    async def handler(request):
        body = {}
        if request.method in ("POST", "PUT", "PATCH") and "json" in request.headers.get("content-type", ""):
            raw = await read_limited(request, 2_000_000)
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return JSONResponse({"error": "The request was not valid JSON"}, 400)
            if not isinstance(body, dict):
                return JSONResponse({"error": "Expected a JSON object"}, 400)
        try:
            out = await run_in_threadpool(fn, request, body)
        except Exception as e:
            return error_response(e)
        return out if isinstance(out, Response) else JSONResponse(out)
    return handler


def error_response(e: Exception) -> JSONResponse:
    if isinstance(e, ApiError):
        return JSONResponse(e.body, e.status)
    if isinstance(e, repo.NotFound):
        return JSONResponse({"error": str(e)}, 404)
    if isinstance(e, repo.Conflict):
        return JSONResponse({"error": str(e)}, 409)
    if isinstance(e, transfer.ImportProblem):
        return JSONResponse({"error": "Nothing was imported. Fix these and try again.", "errors": e.errors[:50],
                             "error_count": len(e.errors)}, 422)
    if isinstance(e, ValidationError):
        fields = {str(x["loc"][0]) if x["loc"] else "": x["msg"].removeprefix("Value error, ") for x in e.errors()}
        name, msg = next(iter(fields.items()))
        return JSONResponse({"error": msg if not name else f"{name.replace('_', ' ')}: {msg}", "fields": fields}, 422)
    if isinstance(e, ValueError):
        return JSONResponse({"error": str(e)}, 422)
    log.error("Unhandled error", exc_info=e)
    return JSONResponse({"error": "Something went wrong on the server. See the container log."}, 500)


async def read_limited(request, limit: int) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "That file is too large")
    return bytes(data)


# --- health, session ------------------------------------------------------
def health(request, body):
    with db.read() as con:
        con.execute("SELECT count(*) FROM series").fetchone()
    return {"status": "ok", "app": "shelf", "desktop": config.DESKTOP, "version": config.VERSION}


def session(request, body):
    return {"auth_required": auth.enabled(), "signed_in": auth.valid(request.cookies.get(auth.COOKIE)),
            "version": config.VERSION, "desktop": config.DESKTOP, "google_key": bool(config.GOOGLE_BOOKS_API_KEY),
            "google_key_fixed": config.GOOGLE_KEY_FROM_ENV}


def login(request, body):
    client = request.client.host if request.client else "?"
    if wait := auth.locked_for(client):
        raise ApiError(429, f"Too many attempts. Try again in {wait} seconds.")
    if not auth.enabled() or not auth.check_password(client, str(body.get("password") or "")):
        raise ApiError(401, "That password is not right")
    out = JSONResponse({"signed_in": True})
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").startswith("https")
    out.set_cookie(auth.COOKIE, auth.issue(), max_age=config.SESSION_DAYS * 86400, httponly=True, samesite="lax",
                   secure=secure)
    return out


def logout(request, body):
    out = JSONResponse({"signed_in": False})
    out.delete_cookie(auth.COOKIE)
    return out


# --- library --------------------------------------------------------------
def overview(request, body):
    """Everything the UI needs in one consistent read."""
    today = date.today()
    with db.read() as con:
        con.execute("BEGIN")
        library, settings, stores = repo.library(con), repo.get_settings(con), repo.get_stores(con)
        where = repo.link_context(con)
        con.execute("COMMIT")
    return {
        "series": library, "settings": settings, "stores": stores,
        "stats": stats.stats(library, settings["currency"], today),
        "upcoming": stats.upcoming(library, stores, where, today),
    }


def series_list(request, body):
    if request.method == "GET":
        with db.read() as con:
            return repo.library(con)
    with db.write() as con:
        sid = repo.save_series(con, body)
        if str(body.get("range") or "").strip():
            repo.add_range(con, sid, {"range": body["range"], "status": "owned",
                                      "format": "digital" if body.get("media_type") == "audiobook" else "physical"})
        return repo.get_series(con, sid)


def series_item(request, body):
    sid = request.path_params["id"]
    if request.method == "GET":
        with db.read() as con:
            return repo.get_series(con, sid)
    with db.write() as con:
        if request.method == "DELETE":
            repo.delete(con, "series", sid)
            return {"deleted": True}
        repo.save_series(con, body, sid)
        return repo.get_series(con, sid)


def series_range(request, body):
    sid = request.path_params["id"]
    with db.write() as con:
        out = repo.add_range(con, sid, body)
    return JSONResponse(out, background=BackgroundTask(jobs.top_up_covers, sid) if body.get("isbns") else None)


def series_hide(request, body):
    if not isinstance(body.get("hidden"), bool):
        raise ValueError("hidden must be true or false")
    with db.write() as con:
        repo.hide_release(con, request.path_params["id"], body.get("number"), body["hidden"])
    return {"hidden": body["hidden"]}


def series_group(request, body):
    with db.write() as con:
        return repo.get_series(con, grouping.group(con, body))


def volume_take_out(request, body):
    with db.write() as con:
        return repo.get_series(con, grouping.take_out(con, request.path_params["id"]))


def volume_create(request, body):
    with db.write() as con:
        v = repo.get_volume(con, repo.save_volume(con, body))
        lookup = v["isbn13"] or con.execute(
            "SELECT 1 FROM series WHERE id=? AND media_type='audiobook'", (v["series_id"],)).fetchone()
    return JSONResponse(v, background=BackgroundTask(jobs.top_up_covers, v["series_id"]) if lookup else None)


def volume_item(request, body):
    vid = request.path_params["id"]
    if request.method == "GET":
        with db.read() as con:
            return repo.get_volume(con, vid)
    with db.write() as con:
        if request.method == "DELETE":
            repo.delete(con, "volumes", vid)
            return {"deleted": True}
        body.pop("series_id", None)
        before = repo.get_volume(con, vid)["isbn13"]
        v = repo.get_volume(con, repo.save_volume(con, body, vid))
    new = v["isbn13"] and v["isbn13"] != before
    return JSONResponse(v, background=BackgroundTask(jobs.top_up_covers, v["series_id"]) if new else None)


def purchase(request, body):
    with db.write() as con:
        return repo.get_volume(con, repo.purchase(con, body))


def purchase_series(request, body):
    with db.write() as con:
        return {"updated": repo.purchase_series(con, request.path_params["id"], body)}


def get_stats(request, body):
    with db.read() as con:
        return stats.stats(repo.library(con), repo.get_settings(con)["currency"], date.today())


def get_upcoming(request, body):
    days = request.query_params.get("days")
    with db.read() as con:
        out = stats.upcoming(repo.library(con), repo.get_stores(con), repo.link_context(con),
                             date.today())
    if days:
        if not days.isdigit():
            raise ValueError("days must be a whole number")
        out["dated"] = [r for r in out["dated"] if r["days"] <= int(days)]
    return out


# --- covers ---------------------------------------------------------------
async def cover_set(request):
    table, row_id = request.path_params["table"], request.path_params["id"]
    if table not in ("series", "volumes"):
        return JSONResponse({"error": "Not found"}, 404)
    data = b"" if request.method == "DELETE" else await read_limited(request, config.MAX_COVER_BYTES)
    is_json = "json" in request.headers.get("content-type", "")

    def work():
        name = None
        if request.method == "POST":
            name = covers.fetch(str(json.loads(data).get("url") or "")) if is_json else covers.store(data)
        with db.write() as con:
            repo.set_cover(con, table, row_id, name)
        return {"cover": f"/api/covers/{name}" if name else None}

    try:
        return JSONResponse(await run_in_threadpool(work))
    except Exception as e:
        return error_response(e)


def cover_get(request, body):
    name = request.path_params["name"]
    path = config.COVERS_DIR / name
    if not covers.NAME.match(name) or not path.is_file():
        raise ApiError(404, "Not found")
    return FileResponse(path, media_type=covers.TYPES[path.suffix[1:]],
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})


# --- settings, stores -----------------------------------------------------
def settings_api(request, body):
    if request.method == "GET":
        with db.read() as con:
            return {"settings": repo.get_settings(con), "stores": repo.get_stores(con),
                    "amazon_domains": links.AMAZON_DOMAINS,
                    "regions": {k: r["name"] for k, r in links.REGIONS.items()}}
    with db.write() as con:
        if isinstance(body.get("settings"), dict):
            repo.update_settings(con, body["settings"])
        if isinstance(body.get("stores"), list):
            if not all(isinstance(s, dict) for s in body["stores"]):
                raise ValueError("Each store must be an object")
            repo.replace_stores(con, body["stores"])
        return {"settings": repo.get_settings(con), "stores": repo.get_stores(con)}


def default_stores(request, body):
    with db.read() as con:
        return links.default_stores(repo.get_settings(con)["region"])


def google_key(request, body):
    key = str(body.get("key") or "").strip()
    if key and not (10 <= len(key) <= 200 and key.isascii() and key.isprintable() and " " not in key):
        raise ValueError("That does not look like an API key")
    config.save_key(key)
    return {"google_key": bool(config.GOOGLE_BOOKS_API_KEY)}


class Windows:
    """Closes the desktop app once its last window has gone.

    Each window holds one connection open. Reloading drops it for a moment, hence the short wait.
    """
    GRACE = 5

    def __init__(self):
        self.open = 0
        self.ever = False
        self.expected = 0.0  # a new window is on its way until this time

    async def watch(self, request):
        if not config.DESKTOP:
            return JSONResponse({"error": "Not found"}, 404)
        app = request.app

        async def stream():
            self.open += 1
            self.ever = True
            self.expected = 0.0
            try:
                yield "retry: 1000\n\n"
                while not app.state.server.should_exit:
                    await asyncio.sleep(1)
                    yield ": here\n\n"
            finally:
                self.open -= 1
                if not self.open:
                    asyncio.get_running_loop().call_later(self.GRACE, self.close_if_unused, app)
        return StreamingResponse(stream(), media_type="text/event-stream")

    def close_if_unused(self, app):
        wait = self.expected - time.monotonic()
        if not self.open and wait > 0:
            asyncio.get_running_loop().call_later(wait, self.close_if_unused, app)
        elif not self.open:
            app.state.server.should_exit = True


windows = Windows()


async def window_coming(request):
    """The launcher found this copy already running and is about to open a window on it."""
    if not config.DESKTOP:
        return JSONResponse({"error": "Not found"}, 404)
    windows.expected = time.monotonic() + 30
    asyncio.get_running_loop().call_later(30, windows.close_if_unused, request.app)
    return JSONResponse({"ready": not request.app.state.server.should_exit})


def quit_app(request, body):
    if not config.DESKTOP:
        raise ApiError(404, "Not found")
    request.app.state.server.should_exit = True
    return {"bye": True}


def open_link(request, body):
    """Open a shop or source page in the default browser. Edge would keep it, because Shelf's window is Edge's."""
    if not config.DESKTOP:
        raise ApiError(404, "Not found")
    url = str(body.get("url") or "")
    if len(url) > 4000 or not url.isprintable() or " " in url or not links.is_web_url(url):
        raise ValueError("That is not a web link")
    try:
        if sys.platform == "win32":
            os.startfile(url)
        elif not webbrowser.open(url):
            raise OSError("no browser")
    except OSError as e:
        log.warning("Could not open the default browser: %s", e)
        raise ApiError(502, "Windows could not open your default browser") from None
    return {"opened": True}


# --- lookups --------------------------------------------------------------
def lookup_isbn(request, body):
    s = domain.clean_isbn(request.path_params["isbn"])
    if not (domain.valid13(s) or domain.valid10(s)):
        raise ValueError("That ISBN is not valid. Check for a mistyped digit")
    return providers.lookup_isbn(s if len(s) == 13 else domain.to13(s))


def lookup_series(request, body):
    q = request.query_params.get("q", "").strip()
    return providers.search_series(q) if len(q) >= 2 else {"results": [], "problems": []}


def refresh_audio(request, body):
    if request.method == "GET":
        return dict(jobs.audio_progress)
    if not jobs.start_audio_refresh():
        raise repo.Conflict("Another update is running. Try again when it finishes.")
    return JSONResponse(dict(jobs.audio_progress), 202, background=BackgroundTask(jobs.refresh_audio))


def audio_series(request, body):
    try:
        if request.method == "POST":
            if "csv" in body:
                return audio.subscriptions(body["csv"])
            if "refresh" in body:
                sid = body["refresh"]
                if type(sid) is not int:
                    raise ValueError("Choose a linked audiobook series")
                with db.read() as con:
                    row = con.execute("SELECT source FROM series WHERE id=? AND media_type='audiobook'", (sid,)).fetchone()
                if not row or not row["source"]:
                    raise ValueError("No linked audiobook series")
                source = json.loads(row["source"])
                guide = audio.CATALOG.call("guide", source["slug"])
                if not guide:
                    raise ValueError("This series is no longer available")
                with db.write() as con:
                    report = audio.apply(con, sid, guide, source, {}, manual=True)
                return JSONResponse(report, background=BackgroundTask(jobs.top_up_covers, sid))
            with db.write() as con:
                saved = audio.track(con, body.get("token"), body.get("choices", {}),
                                    body.get("target"), body.get("audible"))
            return JSONResponse(saved, background=BackgroundTask(jobs.top_up_covers, saved["id"]))
        q = request.query_params
        return audio.preview(q["id"]) if "id" in q else audio.search(q.get("q", ""))
    except providers.Unavailable as e:
        raise ApiError(503, str(e)) from None


def book_search(request, body):
    q = request.query_params
    with db.read() as con:
        lang = q.get("lang") or ("pl" if repo.get_settings(con)["region"] == "PL" else "en")
    out = books.search(q.get("q", "")[:200], q.get("by", "title"), lang)
    with db.read() as con:
        books.mark_known(con, out["results"])
    return out


def book_prices(request, body):
    """Prices for search results on screen: {books: [{isbn13, title, number}]} -> {isbn13: offer}"""
    wanted = body.get("books")
    if not isinstance(wanted, list) or len(wanted) > 60 or not all(isinstance(b, dict) for b in wanted):
        raise ValueError("Ask about up to 60 books at a time")
    with db.read() as con:
        where = repo.get_settings(con)["prices_from"]
    clean = [{"isbn13": str(b.get("isbn13") or ""), "title": str(b.get("title") or ""), "number": b.get("number") and str(b["number"])}
             for b in wanted]
    offers, _, problem = prices.look_up(clean, where)
    return {"offers": offers, "problem": problem}


def series_prices(request, body):
    sid = request.path_params["id"]
    with db.read() as con:
        repo.get_series(con, sid)
        rows, where = prices.due(con, sid), repo.get_settings(con)["prices_from"]
    offers, unsure, problem = prices.look_up(rows, where)
    if problem and not offers:
        raise ApiError(503, f"{problem}. Try again in a few minutes.")
    prices.save([r for r in rows if r["isbn13"] not in unsure], offers)
    return {"asked": len(rows), "found": len(offers)}


def book_add(request, body):
    status = body.get("status") or "wishlist"
    item = body.get("item")
    if not isinstance(item, dict):
        raise ValueError("Choose a book to add")
    with db.write() as con:
        sid = books.add(con, item, status)
        out = repo.get_series(con, sid)
    url = item.get("cover_url")

    def after():
        if url:
            books.fetch_cover(sid, str(url))
        jobs.top_up_covers(sid)
    return JSONResponse(out, background=BackgroundTask(after))


def refresh(request, body):
    if request.method == "GET" or jobs.state["running"]:
        return jobs.state
    jobs.state.update(running=True, done=0, total=0, updated=0, message="")
    return JSONResponse(dict(jobs.state), 202, background=BackgroundTask(jobs.update_all, True))


def series_covers(request, body):
    """Look for this series' missing covers now. Progress is at /lookup/refresh."""
    sid = request.path_params["id"]
    with db.read() as con:
        n = sum(v["cover"] is None or v.get("cover_fallback", False) for v in repo.get_series(con, sid)["volumes"])
    if not jobs.state["running"]:
        jobs.state.update(running=True, done=0, total=0, updated=0, message="")
    return JSONResponse({"missing": n}, 202, background=BackgroundTask(jobs.top_up_covers, sid))


def prices_all(request, body):
    """Check every wanted book. Progress is at /lookup/refresh."""
    if not jobs.state["running"]:
        jobs.state.update(running=True, done=0, total=0, updated=0, message="")
        return JSONResponse(dict(jobs.state), 202, background=BackgroundTask(jobs.check_prices))
    return jobs.state


def series_find(request, body):
    """Look for the series' volume list. With auto=true, use it straight away if there is one clear match."""
    sid = request.path_params["id"]
    with db.read() as con:
        s, region, isbns = repo.get_series(con, sid), repo.get_settings(con)["region"], repo.isbns_of(con, sid)
    if s["media_type"] == "audiobook":
        raise ValueError("Use Add volumes with the audiobook ISBN or release date")
    if body.get("auto") is True:
        out = jobs.sync_series(sid, s["title"], s["media_type"], None)
        if out["status"] == "applied":
            return JSONResponse(out, background=BackgroundTask(jobs.top_up_covers, sid))
        return out
    candidates, problems = discover.find(str(body.get("title") or s["title"]), s["media_type"], region, isbns=isbns)
    return {"status": "choose" if candidates else "none", "candidates": discover.offer(sid, candidates),
            "problems": problems}


def series_source(request, body):
    sid = request.path_params["id"]
    if request.method == "DELETE":
        with db.write() as con:
            con.execute("UPDATE series SET source=NULL WHERE id=?", (sid,))
        return {"source": None}
    c = discover.offered(sid, body.get("index"))
    with db.write() as con:
        report = discover.apply(con, sid, c, discover.source_of(c), add_all=True)
    return JSONResponse({"report": report}, background=BackgroundTask(jobs.top_up_covers, sid))


# --- import, export, sample ----------------------------------------------
def _download(content, name: str, media: str) -> Response:
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def export(request, body):
    kind, stamp = request.path_params["kind"], date.today().isoformat()
    if kind == "backup.zip":
        buf = io.BytesIO()
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(db.snapshot(Path(tmp) / "shelf.db"), "shelf.db")
            for p in sorted(config.COVERS_DIR.iterdir()):
                if covers.NAME.match(p.name):
                    z.write(p, f"covers/{p.name}")
        return _download(buf.getvalue(), f"shelf-backup-{stamp}.zip", "application/zip")
    with db.read() as con:
        if kind == "json":
            return _download(transfer.export_json(con), f"shelf-{stamp}.json", "application/json")
        if kind == "csv":
            return _download(transfer.export_csv(con), f"shelf-{stamp}.csv", "text/csv; charset=utf-8")
    raise ApiError(404, "Not found")


class _DryRun(Exception):
    pass


async def import_file(request):
    q = request.query_params
    data = await read_limited(request, config.MAX_IMPORT_BYTES)

    def work():
        report = {}
        with contextlib.suppress(_DryRun), db.write() as con:
            report = transfer.run_import(con, q.get("filename", ""), data, q.get("settings") == "1")
            if q.get("dry_run") == "1":
                raise _DryRun
            look = repo.get_settings(con)["auto_lookup"]
        dry = q.get("dry_run") == "1"
        return JSONResponse({**report, "dry_run": dry}, background=BackgroundTask(jobs.top_up_covers, None) if not dry and look else None)

    try:
        return await run_in_threadpool(work)
    except Exception as e:
        return error_response(e)


def sample(request, body):
    with db.write() as con:
        removed = seed.remove(con)
        if request.method == "POST":
            seed.load(con)
        return {"removed": removed}


# --- static ---------------------------------------------------------------
async def spa(request):
    rel = request.path_params["path"]
    if rel.startswith("api/"):
        return JSONResponse({"error": "Not found"}, 404)
    root = config.WEB_DIR.resolve()
    path = (root / rel).resolve()
    if rel and path.is_file() and path.is_relative_to(root):
        cache = "public, max-age=31536000, immutable" if rel.startswith("assets/") else "no-cache"
        return FileResponse(path, headers={"Cache-Control": cache})
    if rel.startswith("assets/"):
        return Response("Not found", 404)
    return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


OPEN_PATHS = {"/api/health", "/api/session", "/api/login", "/api/logout"}
HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; "
                                 b"object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"),
]


class Guard:
    """Session check, cross-site write protection and security headers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message["headers"], *HEADERS]
                if scope["path"].startswith("/api/") and not scope["path"].startswith("/api/covers/"):
                    message["headers"].append((b"cache-control", b"no-store"))
            await send(message)

        refusal = self._refuse(scope)
        await (refusal or self.app)(scope, receive, send_with_headers)

    @staticmethod
    def _refuse(scope):
        path = scope["path"]
        if not path.startswith("/api/"):
            return None
        req = Request(scope)
        # On a desktop there is no password, so refuse names that merely point here (DNS rebinding).
        if config.DESKTOP and req.headers.get("host", "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
            return JSONResponse({"error": "Shelf only answers on this computer"}, 403)
        # Browsers cannot send a custom header cross-site without a CORS grant, which this app never gives.
        if req.method not in ("GET", "HEAD") and req.headers.get("x-shelf") != "1":
            return JSONResponse({"error": "Missing X-Shelf header"}, 403)
        if path not in OPEN_PATHS and not auth.valid(req.cookies.get(auth.COOKIE)):
            return JSONResponse({"error": "Please sign in"}, 401)
        return None


@contextlib.asynccontextmanager
async def lifespan(app):
    db.migrate()
    config.load_saved_key()
    with db.write() as con:
        repo.init_defaults(con)
        if config.SEED_SAMPLE_DATA and not con.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone():
            if not con.execute("SELECT 1 FROM series").fetchone():
                seed.load(con)
            con.execute("INSERT INTO settings VALUES ('seeded','true')")
    if not auth.enabled() and not config.DESKTOP:
        log.warning("APP_PASSWORD is not set: anyone who can reach this port can edit the library")
    task = asyncio.create_task(jobs.loop())
    jobs.stopping.clear()
    yield
    jobs.stopping.set()
    task.cancel()


async def http_error(request, exc):
    return JSONResponse({"error": exc.detail}, exc.status_code)


def r(path, fn, *methods):
    return Route(path, endpoint(fn), methods=list(methods) or ["GET"])


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = Starlette(
    lifespan=lifespan,
    middleware=[Middleware(Guard), Middleware(GZipMiddleware, minimum_size=1000)],
    exception_handlers={HTTPException: http_error},
    routes=[
        r("/api/health", health),
        r("/api/session", session),
        r("/api/login", login, "POST"),
        r("/api/logout", logout, "POST"),
        r("/api/overview", overview),
        r("/api/series", series_list, "GET", "POST"),
        r("/api/series/{id:int}", series_item, "GET", "PATCH", "DELETE"),
        r("/api/series/{id:int}/purchase", purchase_series, "POST"),
        r("/api/series/{id:int}/range", series_range, "POST"),
        r("/api/series/{id:int}/covers", series_covers, "POST"),
        r("/api/series/{id:int}/hide", series_hide, "POST"),
        r("/api/series/{id:int}/find", series_find, "POST"),
        r("/api/series/{id:int}/source", series_source, "POST", "DELETE"),
        r("/api/series/group", series_group, "POST"),
        r("/api/volumes", volume_create, "POST"),
        r("/api/volumes/{id:int}/take-out", volume_take_out, "POST"),
        r("/api/volumes/{id:int}", volume_item, "GET", "PATCH", "DELETE"),
        r("/api/purchase", purchase, "POST"),
        r("/api/stats", get_stats),
        r("/api/upcoming", get_upcoming),
        Route("/api/{table}/{id:int}/cover", cover_set, methods=["POST", "DELETE"]),
        r("/api/covers/{name}", cover_get),
        r("/api/settings", settings_api, "GET", "PUT"),
        r("/api/stores/defaults", default_stores),
        r("/api/google-key", google_key, "PUT"),
        r("/api/open", open_link, "POST"),
        r("/api/quit", quit_app, "POST"),
        Route("/api/window", windows.watch, methods=["GET"]),
        Route("/api/window", window_coming, methods=["POST"]),
        r("/api/audio/refresh", refresh_audio, "GET", "POST"),
        r("/api/audio/series", audio_series, "GET", "POST"),
        r("/api/books", book_search),
        r("/api/books/add", book_add, "POST"),
        r("/api/prices", prices_all, "POST"),
        r("/api/books/prices", book_prices, "POST"),
        r("/api/series/{id:int}/prices", series_prices, "POST"),
        r("/api/lookup/isbn/{isbn}", lookup_isbn),
        r("/api/lookup/series", lookup_series),
        r("/api/lookup/refresh", refresh, "GET", "POST"),
        r("/api/export/{kind}", export),
        Route("/api/import", import_file, methods=["POST"]),
        r("/api/sample", sample, "POST", "DELETE"),
        Route("/{path:path}", spa, methods=["GET"]),
    ],
)
