"""Record shapes copied from data.bn.org.pl; Open Library shape from its search API page."""
import urllib.parse

import pytest

from app import books, config, jobs, poland, providers
from test_api import new_series, ok


def rec(author, title, isbns, when, n=None, sub=None, role=None, others=(), genre="Powieść", form="Książki Proza", house="Prószyński i S-ka,", lang="polski", kind="książka"):
    f = [{"001": "x"}, *({"020": {"subfields": x}} for x in isbns)]
    if author:
        f.append({"100": {"subfields": [{"a": author}, {"d": "(1947- )"}] + ([{"e": role}] if role else [])}})
    f.append({"245": {"subfields": [{"a": title}] + ([{"b": sub}] if sub else []) + ([{"n": n}] if n else []) + [{"c": "x"}]}})
    f += [{"260": {"subfields": [{"a": "Warszawa :"}, {"b": house}, {"c": when}]}}]
    f += [{"700": {"subfields": [{"a": a}, {"e": e}]}} for a, e in others]
    return {"language": lang, "kind": kind, "genre": genre, "formOfWork": form, "publisher": house, "marc": {"fields": f}}


KING = [
    rec("King, Stephen", "Lśnienie /", [[{"a": "8373376054"}]], "[2004].", role="Autor"),
    rec("King, Stephen", "Lśnienie /", [[{"a": "9788382574463"}, {"q": "oprawa miękka"}, {"c": "zł 49,99"}]], "2022."),
    rec("King, Stephen.", "Dolores Claiborne /", [[{"a": "8371290942"}, {"c": "zł 69"}]], "1995"),
    rec("King, Stephen", "Stukostrachy.", [[{"a": "9788380973077"}, {"q": "całość"}], [{"a": "9788380973282"}, {"q": "t. 21"}, {"c": "zł 19,99"}]], "2018.", n="Cz. 1 /"),
    rec("Rogak, Lisa", "Stephen King :", [[{"a": "9788380014459"}]], "2010.", sub="biografia.", role="Autor"),
    rec("Nowak, Jan", "Antologia grozy /", [[{"a": "9788382571257"}]], "2015.", others=[("King, Stephen", "Tłumaczenie")]),
    rec("King, Stephen", "The Shining /", [[{"a": "9780307743657"}]], "2012.", lang="angielski"),
    rec("King, Stephen", "Bez ISBN /", [], "1991."),
]


@pytest.fixture
def pl(api, env):
    ok(api.put("/api/settings", json={"settings": {"region": "PL"}}))
    seen = []

    def fake(url, body=None, **k):
        seen.append(url)
        if "data.bn.org.pl" in url:
            q = urllib.parse.parse_qs(url.split("?", 1)[1])
            if "isbnIssn" in q:
                return {"bibs": [r for r in KING if q["isbnIssn"][0] in str(r)]}
            assert q["kind"] == ["książka"] and q["language"] == ["polski"]
            return {"bibs": KING}
        raise OSError
    env.setattr(providers, "http_json", fake)
    env.setattr(jobs, "top_up_covers", lambda *a: None)
    api.seen = seen
    return api


def find(api, q, by="author", **kw):
    return ok(api.get("/api/books", params={"q": q, "by": by, **kw}))


def test_polish_author(pl):
    r = {e["title"]: e for e in find(pl, "stephen king")["results"]}
    assert set(r) == {"Lśnienie", "Dolores Claiborne", "Stukostrachy"}  # not the biography, translations or English books
    b = r["Lśnienie"]
    assert (b["isbn13"], b["rrp"], b["year"], b["author"], b["media"], b["publisher"]) == (
        "9788382574463", 4999, 2022, "Stephen King", "other", "Prószyński i S-ka")
    assert r["Dolores Claiborne"]["rrp"] is None  # a 1995 cover price means nothing today
    assert r["Stukostrachy"]["kind"] == "series" and r["Stukostrachy"]["volumes"][0]["isbn13"] == "9788380973282"


def test_polish_title_and_isbn(pl):
    assert [e["title"] for e in find(pl, "Lsnienie", "title")["results"]] == ["Lśnienie"]  # accents are optional
    r = find(pl, "978-83-8257-446-3")["results"]
    assert len(r) == 1 and r[0]["title"] == "Lśnienie" and r[0]["rrp"] == 4999
    assert find(pl, "x")["results"] == []
    ok(pl.get("/api/books", params={"q": "abc", "by": "colour"}), 422)


def test_add_a_book(pl):
    item = next(e for e in find(pl, "king")["results"] if e["title"] == "Lśnienie")
    assert item["have"] is None
    s = ok(pl.post("/api/books/add", json={"item": item, "status": "owned"}))
    v = s["volumes"][0]
    assert s["single"] and s["media_type"] == "other" and s["author"] == "Stephen King" and s["progress"]["percent"] == 100
    assert v["status"] == "owned" and v["rrp"] == 4999 and v["currency"] == "PLN" and s["gaps"] == []
    item = next(e for e in find(pl, "king")["results"] if e["title"] == "Lśnienie")
    assert item["have"] == {"series_id": s["id"], "status": "owned"}
    ok(pl.post("/api/books/add", json={"item": item}), 409)
    assert ok(pl.get("/api/upcoming"))["next"] == []
    # with no ISBN the shops are searched for the title alone, not "tom 1"
    v = ok(pl.patch(f"/api/volumes/{v['id']}", json={"isbn13": ""}))
    assert v["links"][0]["url"].endswith("q=L%C5%9Bnienie")
    # the daily update has nothing to look for
    pl.seen.clear()
    ok(pl.post("/api/lookup/refresh"), 202)
    assert not [u for u in pl.seen if "title=" in u]


def test_add_a_series(pl):
    item = next(e for e in find(pl, "king")["results"] if e["kind"] == "series")
    s = ok(pl.post("/api/books/add", json={"item": item, "status": "wishlist"}))
    assert not s["single"] and s["status"] == "ongoing" and s["volumes"][0]["status"] == "wishlist"
    for bad in ({}, {"item": {"title": "x", "kind": "series", "volumes": []}}, {"item": {"title": ""}}, {"item": {**item, "title": "y"}, "status": "stolen"}):
        ok(pl.post("/api/books/add", json=bad), 422)


def test_english(api, env):
    docs = [
        {"title": "The Shining", "author_name": ["Stephen King"], "first_publish_year": 1977, "cover_i": 12,
         "isbn": ["8373376054", "9780307743657"], "editions": {"docs": [{"title": "The Shining", "isbn": ["0307743659"]}]}},
        {"title": "Berserk, Vol. 2", "author_name": ["Kentaro Miura"], "isbn": ["9781974725762"]},
        {"title": "Berserk, Vol. 1", "author_name": ["Kentaro Miura"], "isbn": ["9781974727230"]},
        {"title": "Only Polish", "isbn": ["9788382571257"]}, {"title": "No ISBN"},
    ]
    env.setattr(providers, "http_json", lambda url, body=None, **k: {"docs": docs} if "openlibrary.org/search.json" in url else {})
    r = {e["title"]: e for e in find(api, "stephen king")["results"]}  # the UK region means English editions
    assert set(r) == {"The Shining", "Berserk"} and r["The Shining"]["isbn13"] == "9780307743657"
    assert r["The Shining"]["cover_url"] == "https://covers.openlibrary.org/b/id/12-L.jpg"
    assert [v["number"] for v in r["Berserk"]["volumes"]] == ["1", "2"]


def test_google_fills_blanks_when_there_is_a_key(pl, env):
    env.setattr(config, "GOOGLE_BOOKS_API_KEY", "k")
    old = providers.http_json

    def item(title, isbn, ebook=False):
        return {"volumeInfo": {"title": title, "authors": ["Stephen King"], "publishedDate": "2024-05-07", "imageLinks": {"thumbnail": "http://books.google.com/c?id=1&edge=curl"},
                               "industryIdentifiers": [{"type": "ISBN_13", "identifier": isbn}]}, "saleInfo": {"isEbook": ebook}}
    items = [item("Lsnienie", "9788382574463"), item("Nowa powieść", "9788382577761"), item("Plik", "9788382575149", True)]
    env.setattr(providers, "http_json", lambda url, body=None, **k: {"items": items} if "googleapis" in url else old(url))
    r = {e["title"]: e for e in find(pl, "king")["results"]}
    assert r["Lśnienie"]["cover_url"] == "https://books.google.com/c?id=1" and r["Lśnienie"]["rrp"] == 4999
    assert "Nowa powieść" in r and "Plik" not in r and "Lsnienie" not in r


def test_offline(api):
    out = find(api, "king")
    assert out["results"] == [] and "could not be reached" in out["problems"][0]
    assert books.VOLUME.match("Catch 22") is None and poland.readable("King, Stephen.") == "Stephen King"
