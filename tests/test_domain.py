import pytest

from app import domain as d
from app import links


def test_numbers_are_exact():
    assert d.parse_number("14.5") == 14500 and d.format_number(14500) == "14.5"
    assert d.parse_number("0") == 0 and d.format_number(7000) == "7" and d.format_number(1001) == "1.001"
    for bad in ("", "x", "-1", "1.2345", "1e3", "nan"):
        with pytest.raises(ValueError):
            d.parse_number(bad)


def test_ranges():
    assert d.parse_ranges("1-3, 8 – 9, 14.5 3") == [1000, 2000, 3000, 8000, 9000, 14500]
    for bad in ("", "5-1", "a", "1-9000"):
        with pytest.raises(ValueError):
            d.parse_ranges(bad)


def test_money_has_no_float_error():
    assert d.parse_money("0.29", "GBP") == 29 and d.parse_money("£1,234.5", "GBP") == 123450
    assert d.parse_money("550", "JPY") == 550 and d.parse_money("", "GBP") is None
    assert d.money_text(123405, "GBP") == "1234.05" and d.money_text(550, "JPY") == "550"
    assert sum(d.parse_money("0.10", "GBP") for _ in range(3)) == 30
    for bad in ("1.999", "-1", "abc", "NaN", "Infinity"):
        with pytest.raises(ValueError):
            d.parse_money(bad, "GBP")
    assert d.average(5, 2) == 3 and d.average(0, 0) is None


def test_isbn():
    assert d.valid13("9781974725762") and not d.valid13("9781974725763")
    assert d.to10("9781974725762") == "1974725766" and d.to13("1974725766") == "9781974725762"
    assert d.to10("9798898631734") is None


def test_gaps():
    vols = [(n * 1000, "owned") for n in (1, 2, 3, 4, 5, 6, 8, 9, 10)] + [(4500, "owned")]
    p = d.progress(vols, 15)
    assert p.gaps == [7000] and p.owned_main == 9 and p.owned_extra == 1 and p.target == 15
    assert p.next_number == 11000
    # a pre-order fills the gap; a wishlist entry does not; 'missing' side stories are flagged
    assert d.progress(vols + [(7000, "preorder")], 15).gaps == []
    assert d.progress(vols + [(7000, "wishlist"), (9500, "missing")], 15).gaps == [7000, 9500]
    # owning the digital copy means the volume is not missing
    assert d.progress(vols + [(7000, "missing"), (7000, "owned")], 15).gaps == []
    assert d.progress([(11000, "wishlist")], None).gaps == []
    assert d.progress([(5000, "owned")], 3).target == 5


STORES = [dict(key=k, name=n, enabled=1, search_template=s, product_template=p)
          for k, n, _, s, p in links.REGIONS["GB"]["stores"][:3]]


def urls(vol):
    return {x["key"]: (x["url"], x["kind"]) for x in links.build(vol, "A & B", False, STORES, {"amazon": "amazon.co.uk", "word": "Vol"})}


def test_links():
    v = dict(number_milli=7000, isbn13="9781974736201", isbn10=d.to10("9781974736201"), format="physical")
    u = urls(v)
    assert u["waterstones"] == ("https://www.waterstones.com/books/search/term/9781974736201", "search")
    assert u["blackwells"][0] == "https://blackwells.co.uk/bookshop/search/?keyword=9781974736201"
    assert u["amazon"] == (f"https://www.amazon.co.uk/dp/{v['isbn10']}", "product")
    assert urls({"number_milli": 14500})["amazon"][0] == "https://www.amazon.co.uk/s?k=A%20%26%20B%20Vol%2014.5"
    assert urls({**v, "store_urls": {"waterstones": "https://w/x"}})["waterstones"] == ("https://w/x", "saved")
    assert urls({**v, "format": "digital"})["amazon"][1] == "search"  # no guessed Kindle ASIN
    assert "/dp/B07LCCJJF8" in urls({**v, "format": "digital", "asin": "B07LCCJJF8"})["amazon"][0]


def test_templates_are_checked():
    for bad in ("javascript:alert(1)", "https://x/{nope}", "/relative", "https://x/ y", ""):
        with pytest.raises(ValueError):
            links.check_template(bad, True)


def test_side_volume_counts_the_ones_before_it():
    p = d.progress([(1000, "owned"), (4500, "owned")], None)
    assert p.gaps == [2000, 3000, 4000] and p.target == 4


def test_audiobook_links():
    title = "Spice and Wolf"
    v = {"title": "Spice and Wolf, Vol. 20", "number_milli": 20000, "isbn10": "1234567890"}
    for region in ("GB", "PL"):
        result = links.audiobook(v, title, False, links.default_stores(region))
        assert len(result) == 1
        assert result[0]["url"] == "https://www.audible.co.uk/search?keywords=Spice%20and%20Wolf%2C%20Vol.%2020"
    assert links.audiobook({"number_milli": 14500}, "A & B", False, STORES)[0]["url"].endswith("A%20%26%20B%20Vol.%2014.5")
    assert links.audiobook({}, "A & B", True, [])[0]["url"].endswith("A%20%26%20B")
    saved = {"audible-uk": "https://www.audible.co.uk/pd/B012345678", "amazon": "https://www.amazon.co.uk/example"}
    result = links.audiobook(dict(v, asin="B08V87F4GS", store_urls=saved), title, False, STORES)
    assert [x["url"] for x in result] == list(saved.values())
    assert all(x["kind"] == "saved" for x in result)


def test_split_audiobook_volume():
    volumes = [(n, "owned") for n in (1000, 2000, 3100, 3200, 4000)]
    p = d.progress(volumes, None, audiobook=True)
    assert (p.owned_main, p.target, p.owned_extra, p.gaps, p.next_number) == (4, 4, 0, [], 5000)
    assert p.split == {3000: "owned"}
    assert d.progress(volumes, None).gaps == [3000]
    assert d.progress(volumes + [(3000, "missing")], None, audiobook=True).gaps == [3000]
    assert d.progress(volumes + [(3500, "owned")], None, audiobook=True).owned_extra == 1
    assert d.progress([(3500, "owned")], None, audiobook=True).gaps == [1000, 2000, 3000]
    partial = volumes + [(3300, "wishlist")]
    p = d.progress(partial, None, audiobook=True)
    assert p.gaps == [3300] and p.owned_main == 3 and p.split == {3000: "gap"}
    p = d.progress(partial + [(3300, "preorder")], None, audiobook=True)
    assert p.gaps == [] and p.owned_main == 3 and p.split == {3000: "preorder"}


def test_manual_side_stories():
    main = [(1000, "owned"), (3000, "owned")]
    p = d.progress(main, 3, side_stories=((2000, "owned"), (7500, "owned")))
    assert p.side_slots == [2000] and not p.gaps and p.next_number == 4000
    assert (p.owned_main, p.target, p.owned_extra) == (2, 2, 2)
    p = d.progress(main[:1], None, side_stories=((2000, "wishlist"),))
    assert p.next_number == 3000 and p.target == 1
    p = d.progress(main, None, side_stories=((2000, "missing"),))
    assert p.gaps == [2000]
    p = d.progress(main + [(2000, "owned")], None, side_stories=((2000, "owned"),))
    assert p.owned_main == 3 and p.owned_extra == 1 and not p.side_slots
    parts = main + [(2100, "owned"), (2200, "owned")]
    p = d.progress(parts, None, audiobook=True, side_stories=((2300, "owned"),))
    assert p.split == {2000: "owned"} and p.owned_extra == 1 and not p.gaps
    p = d.progress(main, None, audiobook=True, side_stories=tuple(parts[2:]))
    assert not p.split and p.owned_extra == 2 and p.gaps == [2000]
