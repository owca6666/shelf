import json
from datetime import date, timedelta

SOON = (date.today() + timedelta(days=20)).isoformat()


def ok(r):
    assert r.status_code < 300, r.text
    return r.json()


def series(api, title, volumes=(), **kw):
    sid = ok(api.post("/api/series", json={"title": title, **kw}))["id"]
    for number, status, day in volumes:
        ok(api.post("/api/volumes", json={"series_id": sid, "number": number, "status": status, "release_date": day}))
    return sid


def names(api, part):
    return [(r["series_title"], r["number"]) for r in ok(api.get("/api/upcoming"))[part]]


def hide(api, sid, number, hidden=True):
    return api.post(f"/api/series/{sid}/hide", json={"number": number, "hidden": hidden})


def test_hide_and_show_again(api):
    a = series(api, "A", [("1", "owned", None), ("2", "wishlist", SOON), ("3", "wishlist", SOON)])
    b = series(api, "B", [("1", "owned", None)])
    assert names(api, "dated") == [("A", "2"), ("A", "3")] and names(api, "next") == [("B", "2")]
    ok(hide(api, a, "2")), ok(hide(api, a, "2")), ok(hide(api, b, "2"))
    assert names(api, "dated") == [("A", "3")] and names(api, "next") == []
    assert names(api, "hidden") == [("A", "2"), ("B", "2")]
    assert ok(api.get("/api/stats"))["upcoming_count"] == 1
    # The next volume had no record. It stays hidden once it gets one.
    ok(api.post("/api/volumes", json={"series_id": b, "number": "2", "status": "wishlist", "release_date": SOON}))
    assert ("B", "2") not in names(api, "dated")
    ok(hide(api, a, "2", False))
    assert ("A", "2") in names(api, "dated")
    assert hide(api, 999, "1").status_code == 404
    assert hide(api, a, "x").status_code in (400, 422)


def test_completed_series_are_left_out(api):
    series(api, "Done", [("1", "owned", None), ("2", "wishlist", SOON)], status="completed", total_volumes=5)
    series(api, "Done undated", [("1", "owned", None)], status="completed", total_volumes=5)
    series(api, "Own all", [("1", "owned", None), ("2", "owned", None)], total_volumes=2)
    series(api, "Paid for", [("1", "owned", None), ("2", "preorder", SOON)], status="completed", total_volumes=2)
    series(api, "Standalone", [("1", "wishlist", SOON)], status="completed", total_volumes=1, media_type="other")
    assert names(api, "dated") == [("Paid for", "2"), ("Standalone", "1")]
    assert names(api, "next") == [] and names(api, "arrived") == []
    assert ok(api.get("/api/stats"))["upcoming_count"] == 2


def test_a_new_volume_brings_a_series_back(api):
    sid = series(api, "Own all", [("1", "owned", None)], total_volumes=1)
    ok(api.post("/api/volumes", json={"series_id": sid, "number": "2", "status": "wishlist", "release_date": SOON}))
    assert names(api, "dated") == [("Own all", "2")]


def test_hidden_follows_the_book(api):
    sid = series(api, "A", [("1", "owned", None), ("2", "wishlist", SOON)])
    ok(hide(api, sid, "2"))
    vid = next(v["id"] for v in ok(api.get(f"/api/series/{sid}"))["volumes"] if v["number"] == "2")
    ok(api.patch(f"/api/volumes/{vid}", json={"number": "2.5"}))
    assert ok(api.get(f"/api/series/{sid}"))["hidden"] == ["2.5"]
    out = ok(api.post(f"/api/volumes/{vid}/take-out", json={}))
    assert out["hidden"] == ["1"] and names(api, "dated") == []


def test_export_and_import_keep_it(api):
    sid = series(api, "A", [("1", "owned", None), ("2", "wishlist", SOON)])
    ok(hide(api, sid, "2"))
    data = api.get("/api/export/json").content
    assert json.loads(data)["series"][0]["hidden"] == ["2"]
    ok(api.delete(f"/api/series/{sid}"))
    ok(api.post("/api/import?filename=a.json", content=data))
    assert names(api, "hidden") == [("A", "2")]


def test_recently_released(api):
    """The last 90 days, newest first, with what you own. Pre-orders have their own list, and finished series stay out."""
    def add(title, number, owned, days, **fields):
        s = next((x for x in ok(api.get("/api/series")) if x["title"] == title), None) or ok(api.post("/api/series", json={"title": title, **fields}))
        ok(api.post("/api/volumes", json={"series_id": s["id"], "number": number, "status": owned, "release_date": (date.today() + timedelta(days=days)).isoformat()}))
        return s["id"]
    a = add("A", 1, "owned", -91)
    add("A", 2, "owned", -90), add("A", 3, "wishlist", -1), add("A", 4, "preorder", -2), add("A", 5, "wishlist", 0)
    add("Done", 1, "owned", -5, status="completed", total_volumes=3)
    add("Dropped", 1, "wishlist", -5, status="dropped")
    add("Single", 1, "owned", -7, status="completed", total_volumes=1)
    assert names(api, "recent") == [("A", "3"), ("Single", "1"), ("A", "2")]
    assert [r["days"] for r in ok(api.get("/api/upcoming"))["recent"]] == [-1, -7, -90]
    assert names(api, "arrived") == [("A", "4")] and names(api, "dated") == [("A", "5")]
    ok(api.post(f"/api/series/{a}/hide", json={"number": 3, "hidden": True}))
    assert names(api, "recent") == [("Single", "1"), ("A", "2")] and names(api, "hidden") == [("A", "3")]  # so it can come back
    ok(api.post(f"/api/series/{a}/hide", json={"number": 3, "hidden": False}))
    assert names(api, "recent")[0] == ("A", "3") and names(api, "hidden") == []
    ok(api.post(f"/api/series/{a}/hide", json={"number": 2, "hidden": True}))  # an owned one
    assert ("A", "2") not in names(api, "recent") and names(api, "hidden") == [("A", "2")]
