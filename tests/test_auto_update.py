import json

from app import jobs
from test_api import ok
from test_pictures import add, missing, pl  # noqa: F401  (pl is a fixture)


def leave_out(api, sid):
    assert ok(api.patch(f"/api/series/{sid}", json={"auto_update": False}))["auto_update"] is False


def test_left_out_of_every_automatic_step(pl, env):
    synced, dated = [], []
    env.setattr(jobs, "sync_series", lambda sid, *a: synced.append(sid) or {"status": "applied", "report": {"added": 0}})
    env.setattr(jobs.providers, "lookup_isbn", lambda isbn: dated.append(isbn) or {"result": {}, "sources": [], "problems": [], "answered": True})
    a = add(pl, "Nieznana", "manga", ("1", "9788374714143"))
    b = add(pl, "Inna", "manga", ("1", "9788374714006"))
    leave_out(pl, a)
    pl.pages.clear(), dated.clear()
    jobs.update_all(every=True)  # what "Update all series" does, and the daily update does less
    assert synced == [b] and pl.pages == ["Inna"] and dated == ["9788374714006"]
    ok(pl.patch(f"/api/series/{a}", json={"auto_update": True}))
    synced.clear()
    jobs.update_all(every=True)
    assert sorted(synced) == sorted([a, b])


def test_its_own_button_still_works(pl):
    sid = add(pl, "Atak tytanów", "manga", ("14", None))
    v = ok(pl.get(f"/api/series/{sid}"))["volumes"][0]
    ok(pl.delete(f"/api/volumes/{v['id']}/cover")) if v["cover"] else None
    leave_out(pl, sid)
    ok(pl.post(f"/api/series/{sid}/covers"), 202)
    assert missing(pl, sid) == []


def test_kept_by_other_edits_export_and_grouping(api):
    sid = ok(api.post("/api/series", json={"title": "A"}))["id"]
    assert ok(api.get(f"/api/series/{sid}"))["auto_update"] is True
    leave_out(api, sid)
    assert ok(api.patch(f"/api/series/{sid}", json={"notes": "x"}))["auto_update"] is False
    v = ok(api.post("/api/volumes", json={"series_id": sid, "number": "1"}))
    ok(api.post("/api/volumes", json={"series_id": sid, "number": "2"}))
    data = api.get("/api/export/json").content
    assert json.loads(data)["series"][0]["auto_update"] is False
    book = ok(api.post(f"/api/volumes/{v['id']}/take-out", json={}))
    assert book["auto_update"] is False
    ok(api.delete(f"/api/series/{sid}"))
    ok(api.post("/api/import?filename=a.json", content=data))
    assert next(s for s in ok(api.get("/api/export/json"))["series"] if s["title"] == "A")["auto_update"] is False


def test_files_from_older_versions_change_nothing(api):
    sid = ok(api.post("/api/series", json={"title": "A"}))["id"]
    leave_out(api, sid)
    ok(api.post("/api/import?filename=a.json", content=json.dumps({"series": [{"title": "A", "volumes": []}]}).encode()))
    assert ok(api.get(f"/api/series/{sid}"))["auto_update"] is False
