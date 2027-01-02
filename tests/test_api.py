import io
import json
import time
import zipfile
from datetime import date, timedelta

import pytest
from starlette.testclient import TestClient

from app import config, covers, db, jobs, main, providers

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50
day = lambda n: (date.today() + timedelta(days=n)).isoformat()  # noqa: E731


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def new_series(api, **kw):
    return ok(api.post("/api/series", json={"title": "Test", "media_type": "manga", **kw}))


def test_health_and_spa_404(api):
    assert ok(api.get("/api/health"))["status"] == "ok"
    ok(api.get("/api/nope"), 404)


def test_series_and_volume_crud(api):
    s = new_series(api, range="1-6, 8-10", total_volumes=15)
    assert [g["number"] for g in s["gaps"]] == ["7"]
    assert s["progress"]["owned"] == 9 and s["progress"]["percent"] == 60
    assert len(s["gaps"][0]["links"]) == 5 and "Test%20Vol%207" in s["gaps"][0]["links"][0]["url"]
    ok(api.post("/api/series", json={"title": "test", "media_type": "manga"}), 409)

    v = ok(api.post("/api/volumes", json={"series_id": s["id"], "number": "14.5", "isbn13": "978-1-9747-2576-2",
                                          "status": "wishlist"}))
    assert v["number"] == "14.5" and v["isbn10"] == "1974725766" and v["currency"] == "GBP"
    ok(api.post("/api/volumes", json={"series_id": s["id"], "number": "14.5"}), 409)
    v = ok(api.patch(f"/api/volumes/{v['id']}", json={"isbn13": "9798898631734"}))
    assert v["isbn10"] is None  # the old ISBN-10 must not linger
    v = ok(api.patch(f"/api/volumes/{v['id']}", json={"isbn13": ""}))
    assert v["isbn13"] is None and v["status"] == "wishlist"

    bad = ok(api.patch(f"/api/volumes/{v['id']}", json={"isbn13": "9781974725763"}), 422)
    assert "isbn13" in bad["fields"]
    ok(api.patch(f"/api/volumes/{v['id']}", json={"price_paid": 8.99}), 422)  # floats refused
    ok(api.patch(f"/api/volumes/{v['id']}", json={"store_urls": {"x": "javascript:alert(1)"}}), 422)
    ok(api.patch(f"/api/volumes/{v['id']}", json={"release_date": "2026-13-01"}), 422)

    assert ok(api.post(f"/api/series/{s['id']}/range", json={"range": "10-12", "status": "wishlist"})) == {
        "added": 2, "skipped": 1, "isbns": 0}
    ok(api.delete(f"/api/series/{s['id']}"))
    ok(api.get(f"/api/volumes/{v['id']}"), 404)


def test_totals(api):
    s = new_series(api)
    ln = new_series(api, title="Novel", media_type="light_novel")
    def add(sid, n, **kw):
        ok(api.post("/api/volumes", json={"series_id": sid, "number": n, **kw}))
    add(s["id"], 1, price_paid=899, purchase_date="2026-01-31")
    add(s["id"], 2, price_paid=750, purchase_date="2026-02-01")
    add(s["id"], 3)                                                    # owned, price unknown
    add(s["id"], 4, status="preorder", rrp=999, release_date=day(5))
    add(s["id"], 5, status="wishlist", price_paid=5000)                # must not count
    add(s["id"], 6, price_paid=1200, currency="USD", purchase_date="2026-02-01")
    add(ln["id"], 1, price_paid=1000, format="digital")                # no purchase date
    t = ok(api.get("/api/stats"))
    assert t["spent"] == 2649 and t["average"] == 883 and t["owned_count"] == 5
    assert t["unpriced_count"] == 1 and t["undated_spend"] == 1000
    assert t["preorders"] == {"count": 1, "committed": 999, "unpriced": 0}
    assert t["other_currencies"] == [{"currency": "USD", "spent": 1200, "committed": 0}]
    assert t["by_format"]["digital"]["spent"] == 1000 and t["by_media"]["manga"]["spent"] == 1649
    assert [m["month"] for m in t["months"]] == ["2026-01", "2026-02"]
    assert sum(m["manga"] + m["light_novel"] + m["other"] for m in t["months"]) + t["undated_spend"] == t["spent"]
    assert sum(x["spent"] for x in t["by_series"]) == t["spent"]


def test_audiobook_release_is_independent_of_print(api):
    paper = new_series(api, media_type="other")
    ok(api.post("/api/volumes", json={"series_id": paper["id"], "number": 1,
                                       "status": "wishlist", "release_date": day(2)}))
    audio = ok(api.post("/api/books/add", json={"item": {"media": "audiobook", "title": "Test",
                                                         "narrator": "Alex"}, "status": "wishlist"}))
    assert audio["single"] and audio["volumes"][0]["format"] == "digital"
    upcoming = ok(api.get("/api/upcoming"))
    assert upcoming["next"][0]["narrator"] == "Alex"
    vid = audio["volumes"][0]["id"]
    ok(api.patch(f"/api/volumes/{vid}", json={"release_date": day(8)}))
    assert [r["days"] for r in ok(api.get("/api/upcoming"))["dated"]] == [2, 8]
    ok(api.post(f"/api/series/{audio['id']}/hide", json={"number": 1, "hidden": True}))
    upcoming = ok(api.get("/api/upcoming"))
    assert [r["series_id"] for r in upcoming["dated"]] == [paper["id"]]
    assert upcoming["hidden"][0]["series_id"] == audio["id"]
    ok(api.post("/api/purchase", json={"volume_id": vid, "price_paid": 999}))
    stats = ok(api.get("/api/stats"))
    assert stats["by_media"]["audiobook"]["spent"] == stats["months"][0]["audiobook"] == 999


def test_books_and_audiobooks_have_their_own_totals(api):
    paper, audio = new_series(api, media_type="manga"), new_series(api, title="Heard", media_type="audiobook")
    def add(s, n, **kw):
        ok(api.post("/api/volumes", json={"series_id": s["id"], "number": n, **kw}))
    add(paper, 1, price_paid=899), add(paper, 2, status="preorder", rrp=999, release_date=day(5))
    add(audio, 1), add(audio, 2, price_paid=500), add(audio, 4, status="wishlist", release_date=day(9))
    t = ok(api.get("/api/stats"))
    b, a = t["books"], t["audiobooks"]
    assert (b["titles"], b["owned_count"], b["spent"], b["unpriced_count"], b["upcoming_count"]) == (1, 1, 899, 0, 1)
    assert (a["titles"], a["owned_count"], a["spent"], a["unpriced_count"], a["upcoming_count"]) == (1, 2, 500, 1, 1)
    assert b["preorders"]["committed"] == 999 and a["preorders"]["committed"] == 0
    assert sum(f["count"] for f in b["by_format"].values()) == 1
    for k in ("owned_count", "spent", "unpriced_count", "upcoming_count"):
        assert t[k] == a[k] + b[k]
    assert t["completion"]["owned"] == a["completion"]["owned"] + b["completion"]["owned"]


def test_audio_date_changes_only_while_automatic(api, env):
    s = new_series(api, media_type="audiobook")
    v = ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 1, "status": "wishlist"}))
    with db.write() as con:
        con.execute("UPDATE volumes SET isbn13='9781974725762', cover_file='existing.jpg' WHERE id=?", (v["id"],))
    for offset in (5, 12, 20):
        env.setattr(providers, "lookup_isbn", lambda isbn: {
            "answered": True, "problems": [], "result": {"release_date": day(offset)}})
        if offset == 20:
            ok(api.patch(f"/api/volumes/{v['id']}", json={"release_date": day(14)}))
        jobs._top_up(10, None, {}, set(), True)
        assert ok(api.get("/api/upcoming"))["dated"][0]["days"] == (14 if offset == 20 else offset)


def test_audiobook_series_skips_print_discovery(api, env):
    env.setattr(jobs, "sync_series", lambda *a: pytest.fail("Print list requested"))
    item = {"media": "audiobook", "kind": "series", "title": "Recordings",
            "volumes": [{"number": 2, "format": "physical", "release_date": day(-1), "narrator": "Sam"}]}
    s = ok(api.post("/api/books/add", json={"item": item, "status": "preorder"}))
    assert not s["single"]
    assert ok(api.get("/api/upcoming"))["arrived"][0]["format"] == "physical"
    ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}), 422)
    assert jobs._sync_all() == (0, [], "")


@pytest.mark.parametrize("kind", ["csv", "json"])
def test_audio_transfer(api, kind):
    s = new_series(api, media_type="audiobook")
    ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 3, "narrator": "Sam",
                                       "format": "digital", "release_date": day(10), "status": "wishlist"}))
    blob = api.get(f"/api/export/{kind}").content
    ok(api.delete(f"/api/series/{s['id']}"))
    ok(api.post(f"/api/import?filename=x.{kind}", content=blob))
    r = ok(api.get("/api/upcoming"))["dated"][0]
    assert (r["narrator"], r["media_type"], r["days"]) == ("Sam", "audiobook", 10)


def test_upcoming_and_purchase(api):
    s = new_series(api, range="1-2")
    for n, status, when in ((3, "preorder", -3), (4, "preorder", 0), (5, "wishlist", 45), (6, "wishlist", 200)):
        ok(api.post("/api/volumes", json={"series_id": s["id"], "number": n, "status": status,
                                          "release_date": day(when)}))
    new_series(api, title="Dropped", range="1", status="dropped")
    new_series(api, title="Done", range="1-2", status="completed", total_volumes=2)
    new_series(api, title="Behind", range="1", total_volumes=2)
    u = ok(api.get("/api/upcoming"))
    assert [r["number"] for r in u["arrived"]] == ["3"]
    assert [(r["number"], r["days"]) for r in u["dated"]] == [("4", 0), ("5", 45), ("6", 200)]
    assert [(r["series_title"], r["number"]) for r in u["next"]] == [("Behind", "2")]
    assert [r["number"] for r in ok(api.get("/api/upcoming?days=30"))["dated"]] == ["4"]
    assert ok(api.get("/api/stats"))["upcoming_count"] == 3

    b = u["next"][0]
    v = ok(api.post("/api/purchase", json={"series_id": b["series_id"], "number": "2", "price_paid": 499}))
    assert v["status"] == "owned" and v["purchase_date"] == date.today().isoformat()
    v = ok(api.post("/api/purchase", json={"volume_id": u["arrived"][0]["id"], "price_paid": 700,
                                           "purchase_date": "2026-12-01", "purchased_from": "Waterstones"}))
    assert v["price_paid"] == 700 and v["purchase_date"] == "2026-12-01"


def test_settings_and_stores(api):
    d = ok(api.get("/api/settings"))
    stores = d["stores"][::-1] + [{"name": "My Shop", "search_template": "https://my.shop/?q={query}"}]
    out = ok(api.put("/api/settings", json={"stores": stores, "settings": {"amazon_domain": "amazon.com"}}))
    assert out["stores"][0]["key"] == "kindle" and out["stores"][-1]["key"] == "my-shop"
    link = new_series(api, range="2")["gaps"][0]["links"]
    assert "www.amazon.com" in str(link) and "my.shop" in str(link)
    ok(api.put("/api/settings", json={"stores": [{"name": "x", "search_template": "javascript:1"}]}), 422)
    assert len(ok(api.get("/api/settings"))["stores"]) == 10  # failed save rolled back


@pytest.mark.parametrize("kind", ["json", "csv"])
def test_round_trip(api, kind):
    ok(api.post("/api/sample"))
    new_series(api, title='=HYPERLINK("x")', notes="line one\nline, two", range="1")
    v = ok(api.post("/api/volumes", json={"series_id": new_series(api, title="葬送")["id"], "number": 1, "price_paid": 1,
                                          "store_urls": {"waterstones": "https://w.example/1"}}))
    assert v["price_paid"] == 1
    def snap():
        drop = ("id", "series_id", "volume_id", "is_sample", "volumes", "gaps", "created_at", "updated_at")
        return [({k: x for k, x in s.items() if k not in drop},
                 [{k: x for k, x in v.items() if k not in drop} for v in s["volumes"]])
                for s in ok(api.get("/api/series"))]
    before, blob = snap(), api.get(f"/api/export/{kind}").content
    if kind == "csv":
        assert b"'=HYPERLINK" in blob
    # importing over the top changes nothing
    r = ok(api.post(f"/api/import?filename=x.{kind}", content=blob))
    assert r["series_added"] == 0 and r["volumes_added"] == 0 and snap() == before
    for s in ok(api.get("/api/series")):
        ok(api.delete(f"/api/series/{s['id']}"))
    r = ok(api.post(f"/api/import?filename=x.{kind}&dry_run=1", content=blob))
    assert r["series_added"] == 5 and ok(api.get("/api/series")) == []
    ok(api.post(f"/api/import?filename=x.{kind}", content=blob))
    assert snap() == before


def test_import_is_all_or_nothing(api):
    text = "series_title,volume_number,isbn13,price_paid\nA,1,,8.99\nA,2,9781974725763,\nA,3,,8.999\n"
    r = ok(api.post("/api/import?filename=a.csv", content=text.encode()), 422)
    assert len(r["errors"]) == 2 and r["errors"][0].startswith("Row 3") and ok(api.get("/api/series")) == []
    ok(api.post("/api/import?filename=a.csv", content=b"foo,bar\n1,2\n"), 422)
    ok(api.post("/api/import?filename=a.json", content=b"{oops"), 422)


def test_import_keeps_values_the_file_leaves_blank(api):
    s = new_series(api, publisher="VIZ")
    ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 1, "price_paid": 899, "status": "preorder"}))
    ok(api.post("/api/import?filename=a.csv", content=b"series_title,volume_number,volume_title,price_paid\nTest,1,Hi,\n"))
    s = ok(api.get(f"/api/series/{s['id']}"))
    v = s["volumes"][0]
    assert (s["publisher"], v["price_paid"], v["status"], v["title"]) == ("VIZ", 899, "preorder", "Hi")


def test_covers_and_backup(api, env):
    s = new_series(api, range="1")
    c = ok(api.post(f"/api/series/{s['id']}/cover", content=PNG))["cover"]
    assert api.get(c).content == PNG and api.get(c).headers["content-type"] == "image/png"
    ok(api.post(f"/api/series/{s['id']}/cover", content=b"<svg onload=alert(1)>"), 422)
    for url in ("http://127.0.0.1/x.png", "http://192.168.1.1/x", "file:///etc/passwd", "http://[::1]/"):
        ok(api.post(f"/api/series/{s['id']}/cover", json={"url": url}), 422)
    ok(api.get("/api/covers/..%2f..%2fshelf.db"), 404)
    z = zipfile.ZipFile(io.BytesIO(api.get("/api/export/backup.zip").content))
    assert "shelf.db" in z.namelist() and any(n.startswith("covers/") for n in z.namelist())
    ok(api.delete(f"/api/series/{s['id']}/cover"))
    covers.prune(set())
    assert (config.COVERS_DIR / c.rsplit("/", 1)[1]).exists()  # still inside the grace period


def test_lookup_degrades_and_fills_only_blanks(api, env):
    r = ok(api.get("/api/lookup/isbn/9781974725762"))
    assert r["found"] is False and len(r["problems"]) == 1  # no Google key, so only Open Library is asked
    assert ok(api.get("/api/lookup/series?q=frieren"))["results"] == []
    for p in providers.PROVIDERS:
        p._rest_until = 0
    env.setattr(config, "GOOGLE_BOOKS_API_KEY", "k")
    env.setattr(providers, "http_json", lambda url, body=None, **k: {"items": [{"volumeInfo": {
        "title": "T", "publisher": "P", "publishedDate": "2021-11-09" if "googleapis" in url else "2021"}}]}
        if "googleapis" in url else {})
    env.setattr(jobs.time, "sleep", lambda s: None)
    s = new_series(api)
    a = ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 1, "isbn13": "9781974725762"}))
    b = ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 2, "isbn13": "9781974727230",
                                          "release_date": "2000-01-01"}))
    ok(api.post("/api/lookup/refresh"), 202)
    assert ok(api.get("/api/lookup/refresh"))["running"] is False
    assert ok(api.get(f"/api/volumes/{a['id']}"))["release_date"] == "2021-11-09"
    assert ok(api.get(f"/api/volumes/{b['id']}"))["release_date"] == "2000-01-01"
    assert providers.full_date("2026-03") is None


def test_auth(env):
    env.setattr(config, "APP_PASSWORD", "hunter2")
    with TestClient(main.app, headers={"X-Shelf": "1"}) as c:
        ok(c.get("/api/health"))
        for path in ("/api/overview", "/api/export/json", "/api/covers/x"):
            ok(c.get(path), 401)
        ok(c.post("/api/login", json={"password": "no"}), 401)
        r = c.post("/api/login", json={"password": "hunter2"})
        ok(r)
        assert "httponly" in r.headers["set-cookie"].lower()
        ok(c.get("/api/overview"))
        c.cookies.set("shelf_session", "9999999999.aa.bad")
        c.cookies.clear()
        c.cookies.set("shelf_session", "9999999999.aa.bad")
        ok(c.get("/api/overview"), 401)
        c.cookies.clear()
        for _ in range(5):
            c.post("/api/login", json={"password": "no"})
        ok(c.post("/api/login", json={"password": "hunter2"}), 429)


def test_cross_site_writes_are_refused(env):
    with TestClient(main.app) as c:
        ok(c.post("/api/series", json={"title": "x"}), 403)


def test_sample_data(api):
    ok(api.post("/api/sample"))
    ok(api.post("/api/sample"))  # repeatable
    lib = {s["title"]: s for s in ok(api.get("/api/series"))}
    assert [g["number"] for g in lib["Frieren: Beyond Journey's End"]["gaps"]] == ["7"]
    assert any(v["number"] == "4.5" for v in lib["Classroom of the Elite"]["volumes"])
    assert all(v["isbn13"] for s in lib.values() for v in s["volumes"])
    assert ok(api.delete("/api/sample"))["removed"] == 3 and ok(api.get("/api/series")) == []


def test_restart_keeps_data_and_backs_up(env):
    with TestClient(main.app, headers={"X-Shelf": "1"}) as c:
        new_series(c, range="1-3")
        time.sleep(0.3)
    with TestClient(main.app, headers={"X-Shelf": "1"}) as c:
        assert len(ok(c.get("/api/series"))[0]["volumes"]) == 3
    assert list(config.BACKUPS_DIR.glob("shelf-*.db"))
    with db.read() as con:
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    json.dumps({})


def test_many_volumes_with_isbns(api):
    s = new_series(api, range="1")
    r = ok(api.post(f"/api/series/{s['id']}/range", json={"range": "1-3, 4.5, 6", "status": "owned", "price_paid": 899, "isbns": {
        "1": "978-1-9747-2576-2", "2": "1974727238", "3": "", "4.5": " 9781645054375 "}}))
    assert r == {"added": 4, "skipped": 1, "isbns": 1}
    v = {x["number"]: x for x in ok(api.get(f"/api/series/{s['id']}"))["volumes"]}
    assert {n: x["isbn13"] for n, x in v.items()} == {"1": "9781974725762", "2": "9781974727230", "3": None, "4.5": "9781645054375", "6": None}
    assert v["1"]["price_paid"] is None and v["2"]["price_paid"] == 899  # an existing volume only gains its ISBN
    r = ok(api.post(f"/api/series/{s['id']}/range", json={"range": "7-9", "isbns": {"7": "9781974734009", "8": "9781974734008"}}), 422)
    assert r["error"].startswith("Volume 8: '9781974734008' is not a valid ISBN")
    assert len(ok(api.get(f"/api/series/{s['id']}"))["volumes"]) == 5  # nothing half-added
    r = ok(api.post(f"/api/series/{s['id']}/range", json={"range": "1", "isbns": {"1": "9781974734009"}}))
    assert r["isbns"] == 0  # never replaces an ISBN you have
    ok(api.post(f"/api/series/{s['id']}/range", json={"range": "1", "isbns": ["x"]}), 422)


@pytest.mark.parametrize("kind", ["csv", "json"])
def test_manual_side_story(api, kind):
    s = new_series(api, range="1-3")
    path = "/api/volumes/" + str(s["volumes"][1]["id"])
    assert not s["volumes"][1]["side_story"]
    assert ok(api.patch(path, json={"side_story": True}))["side_story"]
    assert ok(api.patch(path, json={"notes": "Keep"}))["side_story"]
    data = api.get("/api/export/" + kind).content
    ok(api.delete("/api/series/" + str(s["id"])))
    ok(api.post("/api/import?filename=shelf." + kind, content=data))
    s = ok(api.get("/api/series"))[0]
    assert s["volumes"][1]["side_story"] and not s["gaps"]
    assert s["progress"]["owned"] == 2 and s["progress"]["extras"] == 1
    ok(api.patch("/api/volumes/" + str(s["volumes"][1]["id"]), json={"side_story": False}))
    assert ok(api.get("/api/series"))[0]["progress"]["owned"] == 3
