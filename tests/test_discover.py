"""Uses the page layouts, headings and field styles found on the real Wikipedia pages."""
import urllib.parse
from datetime import date

import pytest

from app import config, db, discover, domain, jobs, providers, wiki
from test_api import new_series, ok


def isbn(n):
    body = f"978197{n:06d}"
    return body + domain._check13(body)


def vol(n, i, when="May 5, 2020", field="Licensed"):
    return (f"{{{{Graphic novel list\n| VolumeNumber    = {n}\n| OriginalRelDate = August 18, 2019<ref>{{{{cite web|title=a|b}}}}</ref>\n"
            f"| OriginalISBN = 978-4-09-850180-9\n| {field}RelDate = {when}<ref name=\"x\">{{{{cite|date=January 1, 1999}}}}</ref>\n"
            f"| {field}ISBN    = {isbn(i) if i else ''}\n| ChapterList =\n{{{{Numbered list|start=1\n|{{{{nihongo|\"A [[b|c]]\"|x}}}}\n}}}}\n| Summary = One | two\n}}}}\n")


HEAD = "{{Graphic novel list/header\n| Language = Japanese\n}}\n"
FOOT = "{{Graphic novel list/footer}}\n"
PAGES = {
    "List of Frieren chapters": "''Frieren''\n==Volumes==\n" + HEAD + "".join(vol(n, n) for n in range(1, 15))
        + "{{Graphic novel list\n| VolumeNumber = 15\n| LicensedRelDate = —\n| LicensedISBN =\n}}\n" + FOOT,
    "Classroom of the Elite": "== Media ==\n=== Light novels ===\n==== ''Classroom of the Elite'' ====\n" + HEAD
        + vol("1", 101, "February 7, 2019 (digital)<br />May 7, 2019 (physical)") + vol("4.5", 102) + FOOT
        + "==== ''Classroom of the Elite: Year 2'' ====\n" + HEAD + vol(1, 111) + FOOT
        + "==== ''Classroom of the Elite: Year 3'' ====\n" + HEAD + vol(1, 121) + vol(2, 122, "March 23, 2037") + FOOT
        + "=== Manga ===\n==== ''Classroom of the Elite'' ====\n" + HEAD
        + "{{Graphic novel list |VolumeNumber=1 |OriginalISBN=978-4-04-067657-9 |LicensedRelDate=June 1, 2022 |LicensedISBN=" + isbn(131) + "}}\n" + FOOT,
    "Overlord (novel series)": "== Media ==\n=== Light novels ===\n" + HEAD + vol(1, 201) + vol(2, 202) + FOOT + "=== Manga ===\n"
        + HEAD + vol(1, 211) + vol(2, 212) + FOOT + "'''Spin-off'''\n" + HEAD + vol(1, 221) + FOOT,
    "List of One Piece manga volumes": "== Volumes ==\n=== Volumes 1–2 ===\n{{:List of One Piece chapters (1–186)}}\n"
        "=== Volumes 3–current ===\n{{:List of One Piece chapters (187–current)}}\n",
    "List of One Piece chapters (1–186)": "==Volumes==\n" + HEAD + vol(1, 301) + vol(2, 302) + FOOT,
    "List of One Piece chapters (187–current)": "==Volumes==\n" + HEAD + vol(3, 303) + vol(4, 304) + FOOT,
    "Berserk of Gluttony": "== Media ==\n=== Manga ===\n" + HEAD + vol(1, 401) + FOOT,
    "List of Re:Zero volumes": "==Light novels==\n===Volumes===\n" + HEAD + vol(1, 501, field="Licensed") + FOOT
        + "===''Ex''===\n" + HEAD + vol("Ex", 511) + vol("1", 512) + FOOT,
}


@pytest.fixture
def wikipedia(env):
    pages, calls = dict(PAGES), []

    def fake(url, body=None, **k):
        if "anilist" in url:
            return {"data": {"Page": {"media": []}}}
        assert url.startswith("https://en.wikipedia.org/w/api.php?")
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.split("?", 1)[1]).items()}
        calls.append(q)
        if q.get("list") == "search":
            words = wiki.fold(q["srsearch"].split("hastemplate")[0]).split()
            return {"query": {"search": [{"title": t} for t in pages if any(w in wiki.fold(t).split() for w in words)]}}
        return {"query": {"pages": [{"title": t, "revisions": [{"slots": {"main": {"content": pages[t]}}}]}
                                    if t in pages else {"title": t, "missing": True} for t in q["titles"].split("|")]}}
    env.setattr(providers, "http_json", fake)
    env.setattr(jobs, "top_up_covers", lambda *a: None)
    env.setattr(jobs.time, "sleep", lambda s: None)
    return pages


def best(title, media):
    found, problems = discover.find(title, media)
    assert not problems
    return found[0] if found and found[0].get("best") else None


def test_dates():
    assert wiki.print_date("February 7, 2019 (digital)<br />May 7, 2019 (physical)") == "2019-05-07"
    assert wiki.print_date("February 14, 2021 (ebook)<br/>May 14, 2024 (print)") == "2024-05-14"
    assert wiki.print_date("July 09, 2019 (Digital)") is None and wiki.print_date("—") is None
    assert wiki.print_date("March 2027") is None and wiki.print_date("16 March 2027") == "2027-03-16"
    assert wiki._isbn("978-1-61262-980-3|LicensedISBN_note=<br/>") == "9781612629803"
    assert wiki.base_title("List of Naruto chapters (Part II, volumes 49–72)") == "Naruto"


@pytest.mark.parametrize("title,media,first,count", [
    ("Frieren: Beyond Journey's End", "manga", 1, 14),
    ("frieren", "manga", 1, 14),
    ("Classroom of the Elite", "light_novel", 101, 2),
    ("Classroom of the Elite: Year 3", "light_novel", 121, 2),
    ("Classroom of the Elite", "manga", 131, 1),
    ("Overlord", "light_novel", 201, 2),
    ("Overlord", "manga", 211, 2),
    ("One Piece", "manga", 301, 4),
    ("Berserk of Gluttony", "manga", 401, 1),
    ("Re:ZERO -Starting Life in Another World-", "light_novel", 501, 1),
])
def test_picks_the_right_list(wikipedia, title, media, first, count):
    c = best(title, media)
    assert c["volumes"][1000]["isbn13"] == isbn(first) and len(c["volumes"]) == count


def test_does_not_guess(wikipedia):
    for title, media in (("Classroom of the Elite: Year 4", "light_novel"), ("Berserk", "manga"),
                         ("Frieren", "light_novel"), ("Something Else", "manga")):
        assert best(title, media) is None


def test_find_fill_and_follow(api, wikipedia):
    s = new_series(api, title="Frieren: Beyond Journey's End", range="1-6, 8")
    v2 = s["volumes"][1]
    ok(api.patch(f"/api/volumes/{v2['id']}", json={"release_date": "2022-02-02", "isbn13": "9781974725762"}))
    r = ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    assert r["status"] == "applied" and r["report"] == {"added": 7, "isbns": 6, "dates": 6, "moved": 0}
    s = ok(api.get(f"/api/series/{s['id']}"))
    by = {v["number"]: v for v in s["volumes"]}
    assert by["2"]["release_date"] == "2022-02-02" and by["2"]["isbn13"] == "9781974725762"  # yours wins
    assert by["1"]["isbn13"] == isbn(1) and by["1"]["status"] == "owned" and by["7"]["status"] == "wishlist"
    assert [g["number"] for g in s["gaps"]] == ["7"] and s["source"]["page"] == "List of Frieren chapters"

    # The daily check: a moved date is followed, a new volume is added, a deleted one stays deleted.
    ok(api.delete(f"/api/volumes/{by['14']['id']}"))
    ok(api.patch(f"/api/volumes/{by['3']['id']}", json={"release_date": "2001-01-01"}))
    page = PAGES["List of Frieren chapters"]
    wikipedia["List of Frieren chapters"] = page.replace(vol(13, 13), vol(13, 13, "June 1, 2037")).replace(
        vol(3, 3), vol(3, 3, "June 1, 2037")).replace(FOOT, vol(15, 15, "December 1, 2037") + FOOT)
    ok(api.post("/api/lookup/refresh"), 202)
    s = ok(api.get(f"/api/series/{s['id']}"))
    by = {v["number"]: v for v in s["volumes"]}
    assert by["13"]["release_date"] == "2037-06-01" and by["3"]["release_date"] == "2001-01-01"
    assert "14" not in by and by["15"]["release_date"] == "2037-12-01"
    assert "15" in [r["number"] for r in ok(api.get("/api/upcoming"))["dated"]]


def test_choose_when_unsure(api, wikipedia):
    s = new_series(api, title="Classroom of the Elite: Year 4", media_type="light_novel")
    r = ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    assert r["status"] == "choose" and ok(api.get(f"/api/series/{s['id']}"))["volumes"] == []
    pick = next(c for c in r["candidates"] if c["name"].endswith("Year 3"))
    assert pick["numbers"] == [1000, 2000] and pick["upcoming"] == 1
    assert ok(api.post(f"/api/series/{s['id']}/source", json={"index": pick["index"]}))["report"]["added"] == 2
    ok(api.post(f"/api/series/{s['id']}/source", json={"index": 99}), 422)
    assert ok(api.delete(f"/api/series/{s['id']}/source"))["source"] is None


def test_digital_copies_are_left_alone(api, wikipedia):
    s = new_series(api, title="Berserk of Gluttony")
    ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 1, "format": "digital"}))
    r = ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    assert r["report"] == {"added": 0, "isbns": 0, "dates": 0, "moved": 0}


def test_offline(api):
    s = new_series(api, title="Frieren")
    r = ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    assert r["status"] == "none" and "could not be reached" in r["problems"][0]


def test_google_is_offered_not_assumed(api, env, wikipedia):
    env.setattr(config, "GOOGLE_BOOKS_API_KEY", "k")
    wiki_reply = providers.http_json

    def item(title, n, ebook=False, when="2024-05-07"):
        return {"volumeInfo": {"title": title, "publishedDate": when,
                               "industryIdentifiers": [{"type": "ISBN_13", "identifier": isbn(n)}]}, "saleInfo": {"isEbook": ebook}}
    items = [item("Obscure Tale, Vol. 1", 901, True), item("Obscure Tale, Vol. 1", 902), item("Obscure Tale, Vol. 2 (light novel)", 903),
             item("Obscure Tale, Vol. 3 (manga)", 904), item("Obscure Tales Retold, Vol. 1", 905), item("Obscure Tale, Vol. 4", 906, when="2027")]
    env.setattr(providers, "http_json", lambda url, body=None, **k: {"items": items} if "googleapis" in url else wiki_reply(url))
    s = new_series(api, title="Obscure Tale", media_type="light_novel")
    r = ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    assert r["status"] == "choose" and r["candidates"][0]["provider"] == "Google Books"
    ok(api.post(f"/api/series/{s['id']}/source", json={"index": 0}))
    vols = {v["number"]: v for v in ok(api.get(f"/api/series/{s['id']}"))["volumes"]}
    assert set(vols) == {"1", "2", "4"} and vols["1"]["isbn13"] == isbn(902) and vols["4"]["release_date"] is None
    env.setattr(config, "GOOGLE_BOOKS_API_KEY", "")
    changes, unsure, problem = jobs._sync_all()
    assert (changes, unsure) == (0, []) and "needs your key" in problem  # the list has not moved


def test_correcting_an_isbn_keeps_the_date_automatic(api):
    s = new_series(api)
    v = ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 1, "status": "wishlist", "isbn13": isbn(901), "release_date": "2027-03-01"}))

    def listed(when):
        source = {"provider": "wikipedia", "pages": [], "base": "x", "name": "", "media": None, "part": 0}
        with db.write() as con:
            discover.apply(con, s["id"], {"volumes": {1000: {"isbn13": isbn(902), "release_date": when}}}, source, add_all=False)
        return ok(api.get(f"/api/series/{s['id']}"))["volumes"][0]["release_date"]
    with db.write() as con:
        con.execute("UPDATE volumes SET auto_date=release_date WHERE id=?", (v["id"],))  # as if Shelf had found it
    ok(api.patch(f"/api/volumes/{v['id']}", json={"isbn13": isbn(902)}))
    assert listed("2027-04-01") == "2027-04-01"
    ok(api.patch(f"/api/volumes/{v['id']}", json={"release_date": "2027-05-05"}))
    assert listed("2027-06-01") == "2027-05-05"  # what you typed wins


def test_upgrade_from_1_0(env, tmp_path):
    """A 1.0 database gains the new columns, keeps its data and turns daily updates on."""
    from app import db
    from starlette.testclient import TestClient
    from app import main
    db.migrate()
    with db.write() as con:
        con.execute("DROP TRIGGER hidden_follows_volume")
        con.execute("DROP TABLE hidden_releases")
        con.execute("DROP TABLE registry_books")
        con.execute("DROP TABLE registry_blocks")
        con.execute("ALTER TABLE series DROP COLUMN source")
        con.execute("ALTER TABLE series DROP COLUMN auto_update")
        for col in ("auto_date", "shop_price", "shop_currency", "shop_name", "shop_url", "shop_stock", "shop_checked", "cover_checked", "narrator", "side_story"):
            con.execute(f"ALTER TABLE volumes DROP COLUMN {col}")
        con.execute("INSERT INTO settings VALUES ('auto_lookup','false')")
        con.execute("INSERT INTO series (title, media_type, status) VALUES ('Old','manga','ongoing')")
    con = db.connect()
    con.execute("PRAGMA user_version=1")
    con.close()
    env.setattr(jobs, "update_all", lambda: None)
    with TestClient(main.app, headers={"X-Shelf": "1"}) as c:
        assert ok(c.get("/api/series"))[0]["title"] == "Old"
        assert ok(c.get("/api/settings"))["settings"]["auto_lookup"] is True
    assert (config.BACKUPS_DIR / "pre-migration-0001.db").exists() and date.today()
