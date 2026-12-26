"""Products copied from swiatksiazki.pl on 24 December 2026, including what it returns for books it does not have."""
import re

import pytest

from app import config, covers, jobs, prices, providers
from test_api import new_series, ok


def product(name, key, now, full, stock="IN_STOCK", image="https://cdn.swiatksiazki.pl/media/catalog/product/9/x/1.jpg?width=350&height=350"):
    return {"name": name, "url_key": key, "url_suffix": ".html", "stock_status": stock, "small_image": {"url": image},
            "price_range": {"minimum_price": {"final_price": {"value": now, "currency": "PLN"}, "regular_price": {"value": full}}}}


REAL = jobs.top_up_covers
SHOP = {
    "9788382574463": [product("Frieren. U kresu drogi #7 ", "frieren-u-kresu-drogi-7-7312190-ksiazka", 30.05, 34.99)],
    "9781974725762": [product("Frieren: Beyond Journey's End, Vol. 1 ", "frieren-1", 39.87, 52.9)],
    "9788382654554": [product("Harry Potter i więzień Azkabanu. Tom 3 ", "harry-3", 39.64, 65)],
    "9788382643794": [product("Zapiski zielarki #10 ", "z", 26.35, 34.99), product("Colouring Book Stickers Żabka ", "c", 3, 3)],
    "9788371290947": [product("Finanse publiczne (e-book)", "f", 94, 100.58)],
    "9788382571257": [product("Frieren. U kresu drogi #1 ", "frieren-1-pl", 34.99, 34.99, "OUT_OF_STOCK")],
}


@pytest.fixture
def shop(api, env):
    ok(api.put("/api/settings", json={"settings": {"region": "PL"}}))
    asked = []

    def fake(url, body=None, **k):
        if url != "https://www.swiatksiazki.pl/graphql":
            raise OSError
        if ":products(search:\"9" not in body["query"]:
            return {"data": {}}
        isbns = re.findall(r'(b\d+):products\(search:"(\d{13})"', body["query"])
        assert len(isbns) <= 10
        asked.append([i for _, i in isbns])
        return {"data": {k: {"items": SHOP.get(i, [])} for k, i in isbns}}
    env.setattr(providers, "http_json", fake)
    env.setattr(providers, "http_text", lambda url: "")
    env.setattr(covers, "fetch", lambda url: "a" * 32 + ".jpg" if url == "https://cdn.swiatksiazki.pl/media/catalog/product/9/x/1.jpg" else 1 / 0)
    env.setattr(jobs.time, "sleep", lambda s: None)
    env.setattr(jobs, "top_up_covers", lambda *a: None)  # adding a volume looks it up at once; tested below
    api.asked = asked
    return api


@pytest.mark.parametrize("product,title,number,vtitle,same", [
    ("Frieren. U kresu drogi #7 ", "Frieren. U kresu drogi", "7", "", True),
    ("Frieren. U kresu drogi #7 ", "Frieren. U kresu drogi", "8", "", False),
    ("Frieren. U kresu drogi #17", "Frieren. U kresu drogi", "7", "", False),
    ("Frieren #07", "Frieren. U kresu drogi", "7", "", True),
    ("Zapiski zielarki #10 ", "Atak tytanów before the fall", "9", "", False),
    ("Harry Potter i więzień Azkabanu. Tom 3 ", "Harry Potter i więzień Azkabanu", None, "", True),
    ("Harry Potter i więzień Azkabanu. Tom 3 ", "Harry Potter", "2", "Harry Potter i Komnata Tajemnic", False),
    ("Krew elfów. Wiedźmin. Tom 3", "Wiedźmin", "1", "Krew elfów", True),
    ("Finanse publiczne (e-book)", "Dolores Claiborne", None, "", False),
    ("Lśnienie (e-book)", "Lśnienie", None, "", False),
    ("Lsnienie ", "Lśnienie", None, "", True),
    ("Fizjologia człowieka ", "Lśnienie", None, "", False),
    ("1984", "1984", None, "", True), ("To", "To", None, "", True), ("To ja", "Ono", None, "", False),
    ("Berserk", "Berserk", "1", "", True), ("Berserk", "Berserk", "2", "", False),
    ("", "Berserk", None, "", False),
])
def test_only_the_right_book_counts(product, title, number, vtitle, same):
    assert prices.same_book(product, title, number, vtitle) is same


def series(api):
    s = new_series(api, title="Frieren. U kresu drogi")
    for n, isbn, status, kw in (("1", "9788382571257", "owned", {"price_paid": 2500}), ("7", "9788382574463", "wishlist", {}), ("9", "9788382643794", "wishlist", {})):
        ok(api.post("/api/volumes", json={"series_id": s["id"], "number": n, "isbn13": isbn, "status": status, **kw}))
    return s["id"]


def test_series_prices(shop):
    sid = series(shop)
    assert ok(shop.post(f"/api/series/{sid}/prices")) == {"asked": 3, "found": 2}
    s = ok(shop.get(f"/api/series/{sid}"))
    v1, v7, v9 = s["volumes"]
    assert v7["shop"]["price"] == 3005 and v7["shop"]["name"] == "Świat Książki" and v7["shop"]["stock"] is True and v7["rrp"] == 3499
    assert v7["price_paid"] is None and v9["shop"] is None and v9["rrp"] is None
    assert v1["price_paid"] == 2500 and v1["shop"]["stock"] is False
    link = next(x for x in v7["links"] if x["key"] == "swiat-ksiazki")
    assert link == {"key": "swiat-ksiazki", "name": "Świat Książki", "kind": "product",
                    "url": "https://www.swiatksiazki.pl/frieren-u-kresu-drogi-7-7312190-ksiazka.html"}
    assert ok(shop.get("/api/stats"))["spent"] == 2500  # shop prices never count as spending
    # a different ISBN means the price no longer applies
    assert ok(shop.patch(f"/api/volumes/{v7['id']}", json={"isbn13": "9788382575149"}))["shop"] is None


def test_prices_are_only_checked_when_asked(shop, env):
    env.setattr(jobs, "top_up_covers", REAL)
    sid = series(shop)
    jobs.update_all()
    ok(shop.post("/api/lookup/refresh"), 202)
    vs = ok(shop.get(f"/api/series/{sid}"))["volumes"]
    assert [v["shop"] for v in vs] == [None] * 3 and all(v["rrp"] is None for v in vs)
    assert vs[1]["cover"] == "/api/covers/" + "a" * 32 + ".jpg"  # covers are still found
    shop.asked.clear()
    ok(shop.post("/api/prices"), 202)
    assert sorted(sum(shop.asked, [])) == ["9788382574463", "9788382643794"]  # the ones not owned yet
    assert ok(shop.get(f"/api/series/{sid}"))["volumes"][1]["shop"]["price"] == 3005
    assert ok(shop.get("/api/lookup/refresh"))["message"] == "Prices found for 1 of 2 books"


def test_a_lookup_that_arrives_during_another_is_not_lost(shop, env):
    env.setattr(jobs, "top_up_covers", REAL)
    s = new_series(shop, title="Frieren. U kresu drogi")
    assert jobs._lock.acquire(blocking=False)
    ok(shop.post(f"/api/series/{s['id']}/range", json={"range": "1, 7", "status": "wishlist", "isbns": {"1": "9788382571257", "7": "9788382574463"}}))
    assert shop.asked == []
    jobs._lock.release()
    jobs.top_up_covers(999)
    assert len(shop.asked) == 1 and not jobs._waiting
    assert all(v["cover"] for v in ok(shop.get(f"/api/series/{s['id']}"))["volumes"])


def test_shop_down_keeps_the_last_price(shop, env):
    sid = series(shop)
    ok(shop.post(f"/api/series/{sid}/prices"))

    def down(url, body=None, **k):
        raise OSError
    env.setattr(providers, "http_json", down)
    ok(shop.post(f"/api/series/{sid}/prices"), 503)
    assert ok(shop.get(f"/api/series/{sid}"))["volumes"][1]["shop"]["price"] == 3005


def test_prices_in_search_results(shop):
    r = ok(shop.post("/api/books/prices", json={"books": [{"isbn13": "9788382654554", "title": "Harry Potter i więzień Azkabanu"},
                                                          {"isbn13": "9788371290947", "title": "Dolores Claiborne"}, {"isbn13": 'x"){evil}'}]}))
    assert list(r["offers"]) == ["9788382654554"] and r["offers"]["9788382654554"]["price"] == 3964 and r["offers"]["9788382654554"]["rrp"] == 6500
    ok(shop.post("/api/books/prices", json={"books": "x"}), 422)
    ok(shop.put("/api/settings", json={"settings": {"region": "GB"}}))
    assert ok(shop.post("/api/books/prices", json={"books": []}))["offers"] == {}


def test_author_is_filled_in(api, env):
    reply = {"data": {"Page": {"media": [
        {"format": "MANGA", "status": "RELEASING", "volumes": None, "title": {"english": "Frieren: Beyond Journey's End—Prelude: The Manga", "romaji": "x"},
         "staff": {"edges": [{"role": "Story", "node": {"name": {"full": "Mei Hachimoku"}}}]}},
        {"format": "MANGA", "status": "RELEASING", "volumes": None, "title": {"english": "Frieren: Beyond Journey’s End", "romaji": "Sousou no Frieren"},
         "synonyms": ["Frieren at the Funeral"], "staff": {"edges": [
             {"role": "Story", "node": {"name": {"full": "Kanehito Yamada"}}}, {"role": "Art", "node": {"name": {"full": "Tsukasa Abe"}}},
             {"role": "Translator (French)", "node": {"name": {"full": "Someone Else"}}}]}}]}}}
    env.setattr(providers, "http_json", lambda url, body=None, **k: reply if "anilist" in url else {})
    a, b = new_series(api, title="Frieren: Beyond Journey's End"), new_series(api, title="Frieren Something", author="Me")
    for s in (a, b):
        ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    assert ok(api.get(f"/api/series/{a['id']}"))["author"] == "Kanehito Yamada, Tsukasa Abe"
    assert ok(api.get(f"/api/series/{b['id']}"))["author"] == "Me"
    assert ok(api.get("/api/lookup/series?q=frieren"))["results"][1]["author"] == "Kanehito Yamada, Tsukasa Abe"
    assert config.VERSION


def test_an_illustrator_is_not_the_author():
    def author(kind, *credits):
        return providers.ANILIST.author({"format": kind, "staff": {"edges": [{"role": r, "node": {"name": {"full": n}}} for r, n in credits]}})
    assert author("NOVEL", ("Illustration", "Shirabi"), ("Story", "Asato Asato")) == "Asato Asato"
    assert author("NOVEL", ("Art", "Shirabi"), ("Story (vols 1-5)", "Asato Asato")) == "Asato Asato"
    assert author("NOVEL", ("Art", "Shirabi")) == ""  # better empty than wrong
    assert author("MANGA", ("Art", "Tsukasa Abe"), ("Story", "Kanehito Yamada")) == "Kanehito Yamada, Tsukasa Abe"
    assert author("MANGA", ("Original Story", "Asato Asato"), ("Story & Art", "Motoki Yoshihara"), ("Character Design", "Shirabi"),
                  ("Touch-up Art & Lettering (English)", "Someone")) == "Asato Asato, Motoki Yoshihara"
