import pytest

from test_api import PNG, new_series, ok


def book(api, title, author="Andrzej Sapkowski", **kw):
    return ok(api.post("/api/books/add", json={"status": "owned", "item": {"kind": "book", "title": title, "author": author, "media": "other", **kw}}))


@pytest.fixture
def saga(api):
    return [book(api, t) for t in ("Krew elfów", "Wiedźmin", "Czas pogardy")]


def group(api, books, code=200, numbers=(1, 2, 3), **kw):
    return ok(api.post("/api/series/group", json={"items": [{"series_id": b["id"], "number": str(n)} for b, n in zip(books, numbers)], **kw}), code)


def titles(api):
    return sorted(s["title"] for s in ok(api.get("/api/series")))


def test_books_become_a_series(api, saga):
    ok(api.patch(f"/api/volumes/{saga[0]['volumes'][0]['id']}", json={"price_paid": 3999, "purchase_date": "2026-05-01"}))
    cover = ok(api.post(f"/api/series/{saga[0]['id']}/cover", content=PNG))["cover"]
    before = ok(api.get("/api/stats"))
    s = group(api, saga, title="Wiedźmin")  # same name as one of the books
    assert titles(api) == ["Wiedźmin"] and s["author"] == "Andrzej Sapkowski" and s["media_type"] == "other" and not s["single"]
    assert [(v["number"], v["title"], v["status"]) for v in s["volumes"]] == [
        ("1", "Krew elfów", "owned"), ("2", "Wiedźmin", "owned"), ("3", "Czas pogardy", "owned")]
    assert s["volumes"][0]["price_paid"] == 3999 and s["volumes"][0]["cover"] == cover == s["cover"]
    assert s["volumes"][0]["links"][0]["url"].endswith("Krew%20elf%C3%B3w")  # searches for the book, not "Wiedźmin Vol 1"
    after = ok(api.get("/api/stats"))
    assert after["spent"] == before["spent"] and after["owned_count"] == before["owned_count"]


def test_completed_series_knows_its_length(api, saga):
    s = group(api, saga, title="Saga", status="completed", numbers=(1, 2, 4))
    assert s["total_volumes"] == 4 and [g["number"] for g in s["gaps"]] == ["3"]


def test_add_to_an_existing_series(api, saga):
    s = group(api, saga[:2], title="Saga")
    s2 = group(api, saga[2:], numbers=(3,), target_id=s["id"])
    assert s2["id"] == s["id"] and s2["title"] == "Saga" and len(s2["volumes"]) == 3 and titles(api) == ["Saga"]
    extra = book(api, "Sezon burz")
    r = group(api, [extra], 409, numbers=(2,), target_id=s["id"])
    assert "already has a number 2" in r["error"] and "Sezon burz" in titles(api)


def test_mistakes_change_nothing(api, saga):
    manga = new_series(api, title="Manga", range="1-3")
    before = titles(api)
    assert "both number 1" in group(api, saga, 422, numbers=(1, 1, 2), title="X")["error"]
    assert "already a series" in group(api, [manga], 422, title="X")["error"]
    group(api, saga, 422, title=" ")
    group(api, saga, 422, numbers=("a", "b", "c"), title="X")
    group(api, saga, 409, title="Manga", media_type="manga")
    group(api, [], 422, title="X")
    group(api, [{"id": 999}], 404, title="X")
    group(api, saga, 404, target_id=saga[0]["id"])
    assert titles(api) == before


def test_take_a_book_out_again(api, saga):
    s = group(api, saga, title="Saga")
    b = ok(api.post(f"/api/volumes/{s['volumes'][2]['id']}/take-out"))
    assert b["single"] and b["title"] == "Czas pogardy" and b["volumes"][0]["status"] == "owned" and b["author"] == "Andrzej Sapkowski"
    ok(api.post(f"/api/volumes/{b['volumes'][0]['id']}/take-out"), 422)
    for v in s["volumes"][:2]:
        ok(api.post(f"/api/volumes/{v['id']}/take-out"))
    assert titles(api) == ["Czas pogardy", "Krew elfów", "Wiedźmin"]  # the empty series is gone


def test_daily_update_runs_once_a_day(api, env):
    from app import jobs
    runs = []
    env.setattr(jobs, "update_all", lambda: runs.append(1))
    jobs._daily_update()
    jobs._daily_update()
    assert len(runs) == 1
    ok(api.get("/api/settings"))
    from app import db
    with db.write() as con:
        con.execute("DELETE FROM settings WHERE key='last_update'")
    env.setattr(jobs, "update_all", lambda: (runs.append(1), jobs.stopping.set()))  # closed part-way
    jobs._daily_update()
    jobs.stopping.clear()
    env.setattr(jobs, "update_all", lambda: runs.append(1))
    jobs._daily_update()
    assert len(runs) == 3


def test_window_watch_is_desktop_only(api):
    ok(api.get("/api/window"), 404)
