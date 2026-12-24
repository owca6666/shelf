"""Names copied from yatta.pl and swiatksiazki.pl on 24 December 2026."""
import json
import re
import urllib.parse
from datetime import date, timedelta

import pytest

from app import covers, db, jobs, pictures, providers
from test_api import new_series, ok
from test_poland import NONE


def item(name, n):
    return (f'<div id="product_container_large" class="pc_2" ><a href="//yatta.pl/x_{n},{n},p" TITLE="{name}" name="a_{n}"  draggable="true" style="z-index:1;display:block"  id="d_{n}" '
            f'class="draga "><img data-src="//cache2.yatta-static.pl/cache/size200/border0/es4/zoom0/pi0/img=towary/2017-10/{n}.jpg"  draggable="true"></a></div>')


ATAK = ["Plakat A3 Atak Tytanów 01", 'Naklejki Atak Tytanów 001 „Chibi"', "Atak Tytanów #16", "Atak Tytanów - bez żalu #02", "Atak Tytanów #01",
        "Atak Tytanów - Before the Fall #01", "Atak Tytanów #14", "Zestaw Atak Tytanów #01-05", "Atak Tytanów #02 OPRAWA TWARDA"]
SHELF = {"atak tytanow": ATAK, "spy x family": ["SPYxFAMILY #02", "Spy x Family vol 02 GN Manga"],
         "overlord": ["Overlord (LN) #02", "Overlord #02", "Overlord vol 02 Light Novel"], "solo": ["Solo #01"]}
NAMES = [n for v in SHELF.values() for n in v]
url_of = lambda name: f"https://yatta-static.pl/towary/2017-10/{NAMES.index(name)}.jpg"


@pytest.fixture
def pl(api, env):
    ok(api.put("/api/settings", json={"settings": {"region": "PL"}}))
    api.got, api.shop, api.pages, api.kind = [], {}, [], "manga"

    def text(url):
        if "e-isbn" in url:
            return NONE
        if ",p" in url:
            return f"<b>Rodzaj:</b> {api.kind} , literatura <b>Wydawca:</b> Kotori"
        q = urllib.parse.parse_qs(url.split("?")[1])
        api.pages.append(q["s"][0])
        return "".join(item(n, NAMES.index(n)) for n in SHELF.get(pictures.fold(q["s"][0]), []))

    def js(url, body=None, **k):
        if "swiatksiazki" not in url:
            return {}
        asked = re.findall(r'(b\d+):products\(search:("(?:[^"\\]|\\.)*")', body["query"])
        return {"data": {k: {"items": [{"name": n, "url_key": "k", "small_image": {"url": f"https://cdn.swiatksiazki.pl/{i}.jpg?width=350"}}
                                       for i, n in enumerate(api.shop.get(json.loads(q), []))]} for k, q in asked}}

    def fetch(url):
        api.got.append(url)
        return f"{len(api.got):032x}.jpg"
    env.setattr(providers, "http_text", text)
    env.setattr(providers, "http_json", js)
    env.setattr(covers, "fetch", fetch)
    return api


def add(api, title, media, *volumes):
    sid = new_series(api, title=title, media_type=media)["id"]
    ok(api.post(f"/api/series/{sid}/range", json={"range": ",".join(n for n, _ in volumes), "status": "owned", "isbns": {n: i for n, i in volumes if i}}))
    return sid


def missing(api, sid):
    return [v["number"] for v in ok(api.get(f"/api/series/{sid}"))["volumes"] if not v["cover"]]


def test_isbn_unknown_to_the_shop_is_found_by_title(pl):
    sid = add(pl, "Atak tytanów", "manga", ("1", "9788374714006"), ("14", "9788374714143"), ("2", None), ("99", None))
    assert pl.got == [url_of("Atak Tytanów #01"), url_of("Atak Tytanów #14")]
    assert missing(pl, sid) == ["2", "99"]  # volume 2 is only there as another edition
    assert len(pl.pages) == 1  # one request for the series


def test_same_name_in_other_forms(pl):
    add(pl, "Spy x Family", "manga", ("2", "9788380968349"))
    assert pl.got.pop() == url_of("SPYxFAMILY #02")
    add(pl, "Spy × Family", "manga", ("2", "9781974717248"))  # the English edition has its own cover


def test_novel_and_manga_are_told_apart(pl):
    add(pl, "Overlord", "light_novel", ("2", "9788380014459"))
    assert pl.got.pop() == url_of("Overlord (LN) #02")
    add(pl, "Overlord", "manga", ("2", "9788380014466"))
    assert pl.got.pop() == url_of("Overlord #02")
    pl.shop["Solo 1"] = ["Solo. Tom 1"]
    sid = add(pl, "Solo", "light_novel", ("1", "9788382571257"))
    assert missing(pl, sid) == ["1"] and pl.got == []  # its page says manga
    pl.kind = "light novel"
    ok(pl.post(f"/api/series/{sid}/covers"), 202)
    assert missing(pl, sid) == []


def test_english_edition(pl):
    add(pl, "Spy x Family", "manga", ("2", "9781974717248"))
    assert pl.got == [url_of("Spy x Family vol 02 GN Manga")]


@pytest.mark.parametrize("product,title,number,same", [
    ("Overlord. Tom 7. Inwazja na Wielki Grobowiec ", "Overlord", "7", True),
    ("Overlord, Vol. 7 (manga) ", "Overlord", "7", False),
    ("Spy x Family. Tom 1 ", "Spy x Family", "2", False),
    ("Re: Zero Życie w innym świecie od zera. Sanktuarium. Księga 4. Tom 6 ", "Re: Zero Życie w innym świecie od zera", "4", False),
    ("Frieren. U kresu drogi #14 ", "Frieren. U kresu drogi", "1", False),
    ("Frieren. U kresu drogi #1 ", "Frieren: U kresu drogi", "1", True),
    ("Krew elfów ", "Krew elfów", None, True), ("Krew elfów (e-book)", "Krew elfów", None, False), ("Ono", "Ono", None, False),
])
def test_title_must_match_exactly(product, title, number, same):
    assert pictures.same_name(product, title, number) is same


def test_shop_by_title(pl):
    pl.shop["Miecz 7"] = ["Miecz. Tom 17 ", "Miecz. Tom 7 "]
    add(pl, "Miecz", "manga", ("7", "9788380962255"))
    assert pl.got == ["https://cdn.swiatksiazki.pl/1.jpg"]


def test_one_source_down_does_not_stop_the_rest(pl, env):
    def js(url, body=None, **k):
        if "openlibrary" in url:
            raise OSError
        return {"data": {}}
    env.setattr(providers, "http_json", js)
    sid = add(pl, "Atak tytanów", "manga", ("14", "9788374714143"), ("33", "9788374714006"))
    assert missing(pl, sid) == ["33"]
    assert "Open Library could not be reached" in ok(pl.get("/api/lookup/refresh"))["message"]
    with db.read() as con:  # not marked as checked, so tomorrow tries again
        assert con.execute("SELECT count(*) FROM volumes WHERE cover_checked IS NOT NULL").fetchone()[0] == 0


def test_a_failing_google_key_does_not_stop_open_library(pl, env):
    from app import config
    env.setattr(config, "GOOGLE_BOOKS_API_KEY", "k")
    asked = []

    def js(url, body=None, **k):
        if "googleapis" in url:
            raise OSError
        asked.append(url)
        return {}
    env.setattr(providers, "http_json", js)
    add(pl, "Nieznana", "manga", ("1", "9788374714143"), ("2", "9788374714006"), ("3", "9788380962255"))
    assert sum("openlibrary" in u for u in asked) == 3


def test_missing_ones_are_tried_weekly(pl):
    sid = add(pl, "Nieznana", "manga", ("1", "9788374714143"))
    pl.pages.clear()
    jobs.update_all()
    assert pl.pages == []
    with db.write() as con:
        con.execute("UPDATE volumes SET cover_checked=?", ((date.today() - timedelta(days=8)).isoformat(),))
    jobs.update_all()
    assert pl.pages == ["Nieznana"]
    ok(pl.post("/api/lookup/refresh"), 202)
    assert len(pl.pages) == 2 and ok(pl.get(f"/api/series/{sid}"))["volumes"][0].get("cover_checked") is None


def test_adding_an_isbn_later_and_importing_look_at_once(pl):
    sid = new_series(pl, title="Atak tytanów")["id"]
    v = ok(pl.post("/api/volumes", json={"series_id": sid, "number": "14"}))
    assert pl.got == []
    ok(pl.patch(f"/api/volumes/{v['id']}", json={"isbn13": "9788374714143"}))
    assert missing(pl, sid) == []
    ok(pl.put("/api/settings", json={"settings": {"auto_lookup": True}}))
    ok(pl.post("/api/import?filename=a.csv", content="series_title,volume_number,isbn13\nSpy x Family,2,9788380968349\n".encode()))
    assert pl.got[-1] == url_of("SPYxFAMILY #02")
