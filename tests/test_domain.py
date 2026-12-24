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
