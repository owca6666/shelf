"""Replies copied from travellingman.com and books2door.com on 24 December 2026."""
import urllib.parse

import pytest

from app import covers, jobs, prices, providers
from test_api import new_series, ok


def p(title, price, was, stock, path, image="https://cdn.shopify.com/s/files/1/0024/6874/1219/products/9.jpg?v=16"):
    return {"title": title, "price": price, "compare_at_price_max": was, "available": stock, "url": path + "?_pos=1&_psq=x&_ss=e", "image": image}


TM = {"9781974717248": [p("Spy X Family Volume 2", "6.29", "8.99", True, "/products/spy-x-family-volume-2")],
      "9781974725762": [p("Frieren Beyond Journey's End Volume 1", "6.29", "8.99", False, "/products/frieren-beyond-journeys-end-volume-2")]}
B2D = {"9781974717248": [p("Spy x Family, Vol. 2 by Tatsuya Endo", "8.99", "8.99", True, "/products/9781974717248")],
       "9781974725762": [p("Frieren, Vol. 1", "8.99", "0.00", True, "/products/9781974725762", None)],
       "9780241988268": [p("The Thursday Murder Club by Richard Osman", "9.99", "9.99", True, "/products/9780241988268")],
       "9781408855652": [p("Harry Potter and the Philosopher's Stone by J. K. Rowling", "8.99", "8.99", True, "/products/9781408855652"),
                         p("Harry Potter and the Philosophers Stone - Young Adult", "4.99", "7.99", False, "/products/hp-ya"),
                         p("Harry Potter (Damaged)", "1.99", "7.99", True, "/products/hp-damaged")]}


@pytest.fixture
def uk(api, env):
    api.asked, api.down, api.got = [], set(), []

    def fake(url, body=None, headers=None):
        host = url.split("/")[2]
        if host in api.down:
            raise OSError
        if host == "www.swiatksiazki.pl":
            api.asked.append(("PL", body["query"]))
            return {"data": {}}
        if host not in ("travellingman.com", "www.books2door.com"):
            return {}
        assert "cart_currency=GBP" in headers["Cookie"]
        q = urllib.parse.parse_qs(url.split("?")[1])
        assert q["resources[options][fields]"] == ["variants.barcode,variants.sku"]
        api.asked.append((host, q["q"][0]))
        return {"resources": {"results": {"products": (TM if host == "travellingman.com" else B2D).get(q["q"][0], [])}}}
    env.setattr(providers, "http_json", fake)
    env.setattr(covers, "fetch", lambda u: api.got.append(u) or "b" * 32 + ".jpg")
    for s in prices.UK_SHOPS:
        s._rest_until = 0
    ok(api.put("/api/settings", json={"settings": {"region": "PL", "auto_lookup": False}}))
    ok(api.put("/api/settings", json={"settings": {"prices_from": "GB"}}))
    return api


def book(api, isbn, **kw):
    s = new_series(api, title="Spy x Family")
    v = ok(api.post("/api/volumes", json={"series_id": s["id"], "number": 2, "isbn13": isbn, "status": "wishlist", **kw}))
    assert v["shop"] is None
    ok(api.post(f"/api/series/{s['id']}/prices"))
    return s["id"], ok(api.get(f"/api/volumes/{v['id']}"))


def test_cheapest_in_stock(uk):
    sid, v = book(uk, "9781974717248")
    assert (v["shop"]["price"], v["shop"]["currency"], v["shop"]["name"], v["rrp"], v["currency"]) == (629, "GBP", "Travelling Man", 899, "GBP")
    assert v["shop"]["url"] == "https://travellingman.com/products/spy-x-family-volume-2"
    assert uk.got == ["https://cdn.shopify.com/s/files/1/0024/6874/1219/products/9.jpg?width=600"]
    offers, _, _ = prices.look_up([{"isbn13": "9781974725762"}, {"isbn13": "9781408855652"}], "GB")
    a, b = offers["9781974725762"], offers["9781408855652"]
    assert (a["price"], a["shop"], a["rrp"], a["in_stock"]) == (899, "Books2Door", 899, True) and a["cover_url"]  # borrowed from the other shop
    assert b["price"] == 899 and b["url"].endswith("/9781408855652")


def test_settings_keep_poland_otherwise(uk):
    s = ok(uk.get("/api/settings"))["settings"]
    assert (s["region"], s["currency"], s["prices_from"]) == ("PL", "PLN", "GB")
    ok(uk.put("/api/settings", json={"settings": {"prices_from": "FR"}}), 422)
    assert ok(uk.put("/api/settings", json={"settings": {"region": "GB"}}))["settings"]["prices_from"] == "GB"
    assert ok(uk.put("/api/settings", json={"settings": {"region": "PL"}}))["settings"]["prices_from"] == "PL"


def test_changing_shops_drops_old_prices(uk):
    sid, v = book(uk, "9781974717248", price_paid=500, currency="GBP")
    assert v["shop"]
    ok(uk.put("/api/settings", json={"settings": {"auto_lookup": True}}))
    uk.asked.clear()
    ok(uk.put("/api/settings", json={"settings": {"prices_from": "PL"}}))
    v = ok(uk.get(f"/api/volumes/{v['id']}"))
    assert v["shop"] is None and v["price_paid"] == 500 and uk.asked == []


def test_both_splits_by_edition(uk):
    uk.asked.clear()
    prices.look_up([{"isbn13": "9788382571257", "title": "Frieren"}, {"isbn13": "9781974717248"}], "both")
    assert "9788382571257" in next(q for w, q in uk.asked if w == "PL")
    assert {(w, q) for w, q in uk.asked if w != "PL"} == {("travellingman.com", "9781974717248"), ("www.books2door.com", "9781974717248")}
    uk.asked.clear()
    assert prices.look_up([{"isbn13": "9788382571257", "title": "Frieren"}], "GB") == ({}, set(), "") and uk.asked == []


def test_one_shop_down(uk):
    sid, v = book(uk, "9781974717248")
    uk.down = {"travellingman.com"}
    r = ok(uk.post(f"/api/series/{sid}/prices"))
    assert r["found"] == 1 and ok(uk.get(f"/api/volumes/{v['id']}"))["shop"]["name"] == "Books2Door"
    uk.down = {"travellingman.com", "www.books2door.com"}
    ok(uk.post(f"/api/series/{sid}/prices"), 503)
    assert ok(uk.get(f"/api/volumes/{v['id']}"))["shop"]["price"] == 899  # the last known price stays


def test_search_results(uk):
    r = ok(uk.post("/api/books/prices", json={"books": [{"isbn13": "9780241988268", "title": "x"}]}))
    assert r["offers"]["9780241988268"]["price"] == 999


def test_existing_libraries_keep_their_shops(uk):
    from app import db, repo
    for region in ("GB", "PL"):
        with db.write() as con:
            con.execute("DELETE FROM settings WHERE key='prices_from'")
            con.execute("UPDATE settings SET value=? WHERE key='region'", (f'"{region}"',))
            repo.init_defaults(con)
            assert repo.get_settings(con)["prices_from"] == region
