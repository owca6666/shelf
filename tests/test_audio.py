"""Offline subset of the AudioSilo listening guide for Dungeon Crawler Carl."""
from copy import deepcopy

import pytest

from app import audio, covers, db, jobs, providers, repo


@pytest.fixture
def catalogue(env):
    guide = {"name": "Dungeon Crawler Carl", "id": "dungeon-crawler-carl", "language": "en",
             "authors": [{"name": "Matt Dinniman"}], "works_total": 1, "entries": [
                 {"position": "1", "work": {"title": "Dungeon Crawler Carl", "id": "dungeon-crawler-carl", "language": "en"},
                  "recordings": [{"id": "jeff-hays-2021", "release_date": "2021-01-28", "language": "en",
                                  "narrators": [{"name": "Jeff Hays"}], "abridgement": "unabridged"}]}]}
    env.setattr(jobs.books.OPEN_LIBRARY, "call", lambda *args: [])
    env.setattr(jobs.stopping, "wait", lambda seconds: False)
    env.setattr(audio.CATALOG, "pace", providers.Pace(1000, 1000))
    env.setattr(audio.CATALOG, "_rest_until", 0)
    env.setattr(audio.DETAILS, "_rest_until", 0)

    def reply(url):
        if url == audio.BASE + "search?q=Dungeon+Crawler&limit=50":
            return {"results": [{"kind": "series", "name": guide["name"], "id": guide["id"], "language": "en", "works": 8}]}
        if url == audio.BASE.removesuffix("series/") + "works/dungeon-crawler-carl":
            return {"recordings": [{"id": "another", "asin": [{"region": "uk", "asin": "B000000000"}]},
                                   {"id": "jeff-hays-2021", "asin": [{"region": "us", "asin": "B08V8B2CGV"},
                                                                     {"region": "uk", "asin": "B08V87F4GS"}]}]}
        assert url == audio.BASE + "dungeon-crawler-carl/listening-guide?limit=100&offset=0"
        return deepcopy(guide)

    env.setattr(providers, "http_json", reply)
    return guide


url = "/api/audio/series"


def follow(api):
    match = api.get(url, params={"q": "Dungeon Crawler"}).json()[0]
    preview = api.get(url, params={"id": match["id"]}).json()
    assert preview["rows"][0]["versions"][0]["narrator"] == "Jeff Hays"
    result = api.post(url, json={"token": preview["token"]})
    assert result.status_code == 200, result.text
    return result.json()


def test_audio_series(api, catalogue):
    api.post("/api/series", json={"title": catalogue["name"], "media_type": "other"})
    s = follow(api)
    path = "/api/series/" + str(s["id"])
    assert s["source"]["slug"] == catalogue["id"] and s["media_type"] == "audiobook"
    v = s["volumes"][0]
    assert (v["format"], v["status"], v["release_date"]) == ("digital", "wishlist", "2021-01-28")
    assert api.patch(path, json={"notes": "Keep"}).json()["source"]["slug"] == catalogue["id"]
    catalogue["entries"][0]["recordings"][0]["release_date"] = "2021-01-29"
    assert jobs._sync_all()[0] == 1
    assert api.get(path).json()["volumes"][0]["release_date"] == "2021-01-29"
    volume = "/api/volumes/" + str(v["id"])
    api.patch(volume, json={"release_date": "2021-02-01", "status": "owned"})
    second = deepcopy(catalogue["entries"][0])
    second.update(position="2", work={"id": "carls-doomsday-scenario", "title": "Carl's Doomsday Scenario"})
    catalogue["entries"].append(second)
    catalogue["works_total"] = 2
    assert jobs._sync_all()[0] == 1
    a, b = api.get(path).json()["volumes"]
    assert (a["status"], a["release_date"], b["number"]) == ("owned", "2021-02-01", "2")
    api.delete(volume)
    assert jobs._sync_all()[0] == 0
    assert len(api.get(path).json()["volumes"]) == 1
    api.delete(path + "/source")
    assert api.get(path).json()["source"] is None
    assert jobs._sync_all()[0] == 0


def test_audio_preview_guards(api, catalogue):
    assert api.get(url, params={"id": "../other"}).status_code == 422
    assert api.post(url, json={"token": "expired"}).status_code == 422
    preview = api.get(url, params={"id": catalogue["id"]}).json()
    assert api.post(url, json={"token": preview["token"], "choices": {"1": "bad"}}).status_code == 422
    assert not api.get("/api/series").json()
    catalogue["entries"][0]["recordings"] = []
    preview = api.get(url, params={"id": catalogue["id"]}).json()
    assert not preview["rows"] and preview["skipped"] == 1


def test_paused_and_duplicate(api, catalogue):
    s = follow(api)
    preview = api.get(url, params={"id": catalogue["id"]}).json()
    assert api.post(url, json={"token": preview["token"]}).status_code == 409
    assert api.patch("/api/series/" + str(s["id"]), json={"auto_update": False}).status_code == 200
    catalogue["entries"][0]["recordings"][0]["release_date"] = "2021-01-29"
    assert jobs._sync_all()[0] == 0



def test_tracker_csv_and_audible_series_link(api, catalogue):
    link = "https://www.audible.co.uk/series/Dungeon-Crawler-Audiobooks/B012345678?ref=test"
    csv = ("Series,Status,URL,Latest Released,Next Book,Next Release Date\r\n"
           f'Dungeon Crawler,Ongoing,{link},"Book, one",Book two,2200-01-01\r\n')
    rows = api.post(url, json={"csv": csv}).json()
    assert rows[0]["latest"] == "Book, one" and rows[0]["date"] is None
    assert rows[0]["url"] == "https://www.audible.co.uk/series/x/B012345678"
    assert api.get(url, params={"q": link}).json()[0]["id"] == catalogue["id"]
    assert api.get(url, params={"q": link.replace("audible.co.uk", "example.org")}).status_code == 422
    assert api.post(url, json={"csv": "unrelated"}).status_code == 422
    assert not api.get("/api/series").json()


def test_link_and_refresh_preserve_local_volumes(api, catalogue):
    s = api.post("/api/series", json={"title": "Carl", "media_type": "audiobook", "auto_update": False}).json()
    api.post("/api/volumes", json={"series_id": s["id"], "number": 2, "status": "owned", "title": "Mine"})
    preview = api.get(url, params={"id": catalogue["id"]}).json()
    r = api.post(url, json={"token": preview["token"], "target": s["id"]}).json()
    assert r["id"] == s["id"] and r["volumes"][1]["title"] == "Mine"
    catalogue["entries"][0]["recordings"][0]["release_date"] = "2021-02-01"
    assert jobs._sync_all()[0] == 0
    assert api.post(url, json={"refresh": s["id"]}).json()["dates"] == 1
    saved = api.get("/api/series/" + str(s["id"])).json()
    assert saved["source"]["changes"] and not saved["auto_update"]


def test_edition_choice_is_stable(api, catalogue):
    entries = catalogue["entries"]
    entries[0]["recordings"].append({"id": "other", "abridgement": "abridged", "release_date": "2200-01-01"})
    entries.append({**entries[0], "position": "1-3"})
    catalogue["works_total"] = 2
    preview = api.get(url, params={"id": catalogue["id"]}).json()
    assert preview["skipped"] == 1
    result = api.post(url, json={"token": preview["token"], "choices": {"1": "other"}}).json()
    assert result["volumes"][0]["release_date"] is None
    entries[0]["recordings"].pop()
    assert jobs._sync_all()[0] == 0


def test_track_downloads_guide_cover_and_keeps_it(api, catalogue, env):
    link = "https://example.org/art.jpg"
    catalogue["entries"][0]["work"]["cover_url"] = link
    requests = []

    def download(address):
        requests.append(address)
        return covers.store(b"\xff\xd8\xff" + b"0" * 50)

    env.setattr(covers, "fetch", download)
    s = follow(api)
    path = "/api/series/" + str(s["id"])
    saved = api.get(path).json()["volumes"][0]
    assert requests == [link] and saved["cover"] and not saved["isbn13"]
    assert api.get(saved["cover"]).status_code == 200
    catalogue["entries"][0]["work"]["cover_url"] = "https://example.org/new.jpg"
    assert api.post(url, json={"refresh": s["id"]}).status_code == 200
    assert requests == [link] and api.get(path).json()["volumes"][0]["cover"] == saved["cover"]


def test_old_link_and_failed_download_retry(api, catalogue, env):
    s = follow(api)
    vid = s["volumes"][0]["id"]
    with db.write() as con:
        con.execute("UPDATE series SET source=json_remove(source, '$.artwork') WHERE id=?", (s["id"],))
        con.execute("UPDATE volumes SET cover_checked=NULL WHERE id=?", (vid,))
    catalogue["entries"][0]["work"]["cover_url"] = "https://example.org/art.jpg"
    env.setattr(jobs.books.OPEN_LIBRARY, "call", lambda *args: [])
    env.setattr(covers, "fetch", lambda url: (_ for _ in ()).throw(ValueError("offline")))
    jobs.top_up_covers(s["id"])
    with db.read() as con:
        assert con.execute("SELECT cover_checked FROM volumes WHERE id=?", (vid,)).fetchone()[0] is None
    env.setattr(covers, "fetch", lambda url: "backfill.jpg")
    jobs.top_up_covers(s["id"])
    with db.read() as con:
        assert repo.get_volume(con, vid)["cover"] == "/api/covers/backfill.jpg"


def test_missing_guide_cover_checks_book_title_and_author(api, catalogue, env):
    s = follow(api)
    book = {"title": catalogue["name"], "author": "Matt Dinniman", "cover_url": "https://example.org/book.jpg"}
    env.setattr(jobs.books.OPEN_LIBRARY, "call", lambda *args: [
        dict(book, author="Wrong author", cover_url="https://example.org/wrong.jpg"), book])
    requests = []
    env.setattr(covers, "fetch", lambda address: requests.append(address) or "book.jpg")
    jobs.top_up_covers(s["id"])
    assert requests == [book["cover_url"] + "?default=false"]
    with db.read() as con:
        saved = repo.get_series(con, s["id"])["volumes"][0]
        assert saved["release_date"] == "2021-01-28" and not saved["isbn13"]


def test_audible_links_for_tracked_recordings(api, catalogue):
    s = follow(api)
    assert s["volumes"][0]["links"][0]["kind"] == "search"
    path = "/api/volumes/" + str(s["volumes"][0]["id"])
    v = api.get(path).json()
    assert v["asin"] == "B08V87F4GS"
    assert v["links"] == [{"key": "audible-uk", "name": "Audible UK", "kind": "product",
                            "url": "https://www.audible.co.uk/pd/B08V87F4GS"}]
    api.patch(path, json={"asin": "B012345678"})
    jobs.top_up_covers(s["id"])
    assert api.get(path).json()["links"][0]["url"].endswith("/B012345678")


def test_no_uk_asin_keeps_search(api, catalogue, env):
    env.setattr(audio.DETAILS, "call", lambda *a: None)
    s = follow(api)
    v = api.get("/api/volumes/" + str(s["volumes"][0]["id"])).json()
    assert not v["asin"]
    assert [link["kind"] for link in v["links"]] == ["search"]
