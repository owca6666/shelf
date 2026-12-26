"""Record shapes copied from data.bn.org.pl and e-isbn.pl on 24 December 2026."""
import re
import ssl
import urllib.error
import urllib.parse

import pytest

from app import db, domain, jobs, links, poland, providers
from test_api import new_series, ok


def bib(title, sub, n, isbns, when, genre="Manga Fantasy", language="polski", form="Książki Komiksy i książki obrazkowe", publisher="Waneko"):
    s245 = [{"a": title}] + ([{"b": sub}] if sub else []) + ([{"n": x} for x in ([n] if isinstance(n, str) else n)]) + [{"c": "autor."}]
    return {"language": language, "genre": genre, "formOfWork": form, "publisher": publisher, "marc": {"leader": "x", "fields": [
        {"001": "b1"}, *({"020": {"ind1": " ", "subfields": x}} for x in isbns),
        {"245": {"subfields": s245}}, {"260": {"subfields": [{"a": "Warszawa :"}, {"c": when}]}}]}}


def onix(isbn, title, part, when, form="BC"):
    return (f'<ONIXMessage xmlns="http://ns.editeur.org/onix/3.0/reference" release="3.0"><Header/><Product datestamp="20260720">'
            f"<ProductIdentifier><ProductIDType>15</ProductIDType><IDValue>{isbn}</IDValue></ProductIdentifier><ProductIdentifier>"
            f"<ProductIDType>01</ProductIDType><IDValue>b1000002939998</IDValue></ProductIdentifier><DescriptiveDetail><ProductForm>{form}"
            f"</ProductForm><TitleDetail><TitleElement><PartNumber>{part}</PartNumber><TitleText>{title}</TitleText></TitleElement></TitleDetail>"
            f"</DescriptiveDetail><PublishingDetail><PublishingDate><PublishingDateRole>01</PublishingDateRole><Date>{when}</Date></PublishingDate>"
            f"</PublishingDetail></Product></ONIXMessage>")


def onix_page(books, more=""):
    """books: {isbn: (title, part, date)}. Several records in one reply, with the address of the next page."""
    products = "".join(re.search(r"<Product .*</Product>", onix(i, *b))[0] for i, b in books.items())
    link = f' eisbn:nextPage="{more.replace("&", "&amp;")}"' if more else ""
    return ('<ONIXMessage release="3.0" xmlns:eisbn="http://e-isbn.pl" xmlns="http://ns.editeur.org/onix/3.0/reference"'
            f"{link}><Header/>{products}</ONIXMessage>")


NONE = '<ONIXMessage xmlns="http://ns.editeur.org/onix/3.0/reference" release="3.0"><Header/></ONIXMessage>'
NOVEL = dict(genre="Fantastyka Powieść", form="Książki")
RE = "Re: zero :"
RE_SUB = "życie w innym świecie od zera = Life in a different world from zero : light novel."
BIBS = [
    bib("Frieren :", "u kresu drogi.", "1 /", [[{"a": "9788382571257"}, {"q": "(oprawa miękka) :"}, {"c": "zł 29,99 : zł 32,99 : zł 34,99"}]], "maj 2023."),
    bib("Frieren :", "u kresu drogi.", "13 /", [[{"a": "9788382577761"}, {"c": "zł 32,99 : zł 34,99"}]], "lipiec 2025."),
    bib("Atak tytanów =", "Shingeki no Kyojin.", "14 /", [[{"a": "9788374714006"}, {"q": "całość"}], [{"a": "9788374714143"}, {"q": "t. 14"}, {"c": "zł 25,20"}]], "2017."),
    bib("Atak tytanów :", "before the fall.", "6 /", [[{"a": "9788382643763"}, {"q": "(oprawa miękka ; t. 6) :"}, {"c": "zł 63"}]], "kwiecień 2026."),
    bib("Zapiski zielarki.", "", "7 /", [[{"a": "9788382571424"}, {"q": "(oprawa twarda ;"}, {"q": "edycja specjalna) :"}, {"c": "zł 49,99"}],
                                       [{"a": "9788382571417"}, {"q": "(oprawa miękka ;"}, {"q": "edycja zwykła) :"}, {"c": "zł 34,99"}]], "kwiecień 2023."),
    bib("Spy x Family.", "", ["Vol. 2,"], [[{"z": "9788380968349"}, {"q": "(ponownie nadany ;"}, {"q": "t. 2) :"}, {"c": "zł 24,99"}]], "2024."),
    bib("Sword Art Online Progressive.", "", "001 /", [[{"a": "9788366132573"}, {"c": "zł 29,90"}]], "lipiec 2019.", **NOVEL),
    bib(RE, RE_SUB, "4 /", [[{"a": "9788380962255"}, {"q": "t. 4"}, {"c": "zł 24,99"}]], "2017.", **NOVEL),
    bib("Overlord.", "", "7 /", [[{"a": "9788380014459"}, {"c": "zł 24,99"}]], "marzec 2019."),
    bib("Overlord wojna.", "", "2 /", [[{"a": "9788380014459"}]], "2001.", genre="Artykuł z czasopisma naukowego", form=""),
    bib("Frieren.", "", "1 /", [[{"a": "9781974725762"}]], "2021.", language="angielski"),
]
BOOKS = {
    "9788382571257": ("Frieren. U kresu drogi", "1", "20230424"), "9788382577761": ("Frieren. U kresu drogi", "13", "20250707"),
    "9788382574463": ("Frieren. U kresu drogi", "7", "20240617"), "9788382643763": ("Atak Tytanów Before the Fall", "6", "20260309"),
    "9788382643794": ("Atak Tytanów Before the Fall", "9", "20371214"), "9788374714143": ("Atak tytanów =Shingeki no Kyojin.", "14", "20171230"),
    "9788382571424": ("Zapiski zielarki", "7", "20230405", "BB"), "9788382571417": ("Zapiski zielarki", "7", "20230405"),
    "9788380962255": ("Re: Zero- Życie w innym świecie od zera (LN)", "4", "20171009"),
    "9788380962262": ("Re: Zero- Życie w innym świecie od zera (LN)", "5", "20171208"),
    "9788380962330": ("Re: Zero Życie w innym świecie od zera. Księga 1- Dzień w stolicy", "1", "20170424"),
}


@pytest.fixture
def polish(api, env):
    ok(api.put("/api/settings", json={"settings": {"region": "PL"}}))

    def words(url, key):
        return poland.fold(urllib.parse.parse_qs(url.split("?", 1)[1])[key][0]).split()

    def fake_json(url, body=None, **k):
        if "data.bn.org.pl" in url:
            want = words(url, "title")
            return {"nextPage": "https://data.bn.org.pl/api/x", "bibs": [b for b in BIBS if all(
                w in poland.fold(" ".join(v for s in b["marc"]["fields"][-2]["245"]["subfields"] for v in s.values())).split() for w in want)]}
        if "wikipedia" in url:
            return {"query": {"search": [], "pages": []}}
        raise OSError

    def fake_text(url):
        assert url.startswith("https://e-isbn.pl/IsbnWeb/api.xml?")  # its website search refuses programs
        q = urllib.parse.parse_qs(url.split("?", 1)[1])
        if "prefix" in q:
            return onix_page({i: b for i, b in BOOKS.items() if i.startswith(q["prefix"][0])})
        isbn = q["isbn"][0]
        return onix(isbn, *BOOKS[isbn]) if isbn in BOOKS else NONE
    env.setattr(providers, "http_json", fake_json)
    env.setattr(providers, "http_text", fake_text)
    env.setattr(jobs, "top_up_covers", lambda *a: None)
    env.setattr(jobs.time, "sleep", lambda s: None)
    return api


def auto(api, title, media):
    s = new_series(api, title=title, media_type=media)
    r = ok(api.post(f"/api/series/{s['id']}/find", json={"auto": True}))
    return r, {v["number"]: v for v in ok(api.get(f"/api/series/{s['id']}"))["volumes"]}


def test_polish_prices():
    for text in ("34,99", "34.99", "34,99 zł", "34,99 PLN"):
        assert domain.parse_money(text, "PLN") == 3499
    assert domain.parse_money("1 234,50 zł", "PLN") == domain.parse_money("1.234,50", "PLN") == 123450
    assert domain.parse_money("1,234.50", "GBP") == 123450 and domain.parse_money("29,9", "PLN") == 2990


@pytest.mark.parametrize("title", ["Frieren", "Frieren. U kresu drogi", "Frieren: U kresu drogi", "frieren - u kresu drogi"])
def test_frieren(polish, title):
    r, v = auto(polish, title, "manga")
    assert r["status"] == "applied" and set(v) == {"1", "7", "13"}  # 7 is only in the publisher's list
    assert v["1"]["isbn13"] == "9788382571257" and v["1"]["release_date"] == "2023-04-24"
    assert v["1"]["rrp"] == 3499 and v["1"]["currency"] == "PLN" and v["1"]["status"] == "wishlist"


def test_main_series_and_spin_off_stay_apart(polish):
    r, v = auto(polish, "Atak tytanów", "manga")
    assert r["status"] == "applied" and set(v) == {"14"} and v["14"]["isbn13"] == "9788374714143"
    assert v["14"]["release_date"] is None  # 30 December only means "some time in 2017"
    r, v = auto(polish, "Atak Tytanów: Before the Fall", "manga")
    assert set(v) == {"6", "9"} and v["6"]["rrp"] == 6300 and v["6"]["release_date"] == "2026-03-09"
    assert [x["number"] for x in ok(polish.get("/api/upcoming"))["dated"]] == ["9"]  # announced, not yet published
    assert auto(polish, "Atak tytanów: Lost Girls", "manga")[0]["status"] == "choose"


def test_editions_and_media(polish):
    assert auto(polish, "Zapiski zielarki", "manga")[1]["7"]["isbn13"] == "9788382571417"  # the ordinary paperback
    assert auto(polish, "Spy x Family", "manga")[1]["2"]["isbn13"] == "9788380968349"
    assert auto(polish, "Sword Art Online Progressive", "light_novel")[1]["1"]["rrp"] == 2990
    r, v = auto(polish, "Re:Zero", "light_novel")
    assert r["status"] == "applied" and set(v) == {"4", "5"} and v["4"]["release_date"] == "2017-10-09"
    assert auto(polish, "Overlord", "light_novel")[0]["status"] == "choose"  # only the manga is there


def test_one_source_down(polish, env):
    def down(url):
        raise OSError
    env.setattr(providers, "http_text", down)
    r, v = auto(polish, "Frieren", "manga")
    assert r["status"] == "applied" and set(v) == {"1", "13"} and v["1"]["release_date"] is None


def asked(env, answer):
    """Record what the registry is sent. -> events"""
    events = []

    def fake_text(url):
        events.append("book")
        return answer(url.rpartition("=")[2], len(events))
    env.setattr(providers, "http_text", fake_text)
    env.setattr(poland.time, "sleep", lambda s: events.append("pause"))
    return events


ISBNS = [s + domain._check13(s) for s in (f"97883{n:07d}" for n in range(1, 201))]


def test_registry_is_asked_slowly(env):
    events = asked(env, lambda isbn, n: onix(isbn, "Miecz", "1", "20260105"))
    assert poland.registry_dates([*ISBNS[:9], ISBNS[0]]) == dict.fromkeys(ISBNS[:9], "2026-01-05")
    assert events == ["pause", *["book"] * 4, "pause", *["book"] * 4, "pause", "book"]
    events.clear()
    assert len(poland.registry_dates(ISBNS)) == events.count("book") == poland.MOST


def test_registry_trouble_keeps_the_dates_found(env):
    def answer(isbn, n):
        if isbn in ISBNS[4:]:
            raise urllib.error.HTTPError("", 400, "", None, None)
        return onix(isbn, "Miecz", "1", "20260105")
    events = asked(env, answer)
    assert set(poland.registry_dates(ISBNS[:20])) == set(ISBNS[:4])
    assert events.count("pause") == 2  # it stops asking


def test_only_matching_books_are_asked_about(api, env):
    env.setattr(poland.LIBRARY, "rows", lambda title: [{**r, "media": "other"} for r in map(poland.read_bib, BIBS) if r and r["number"] is not None])
    events = asked(env, lambda isbn, n: NONE)
    poland.search("Zapiski zielarki")
    assert events == ["pause", "book"]


def test_publisher_part_of_an_isbn():
    for isbn, start in (("9788382643794", "978838264"), ("9788366132573", "9788366132"), ("9788391325056", "97883913250"),
                        ("9788324987221", None), ("9788301000000", None), ("9781974725762", None)):
        assert poland.block(isbn) == start  # None: English, or a publisher too big to read


def lists(env, books):
    """A registry that answers publishers' lists two books at a time. -> what it was asked"""
    seen = []

    def fake_text(url):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.split("?", 1)[1]).items()}
        seen.append((q["prefix"], q.get("dateFrom"), int(q.get("idFrom", 0))))
        found, at = [i for i in books if i.startswith(q["prefix"])], int(q.get("idFrom", 0))
        return onix_page({i: books[i] for i in found[at:at + 2]}, f"{poland.API}prefix={q['prefix']}&max=100&idFrom={at + 2}" if at + 2 < len(found) else "")
    env.setattr(providers, "http_text", fake_text)
    return seen


def age(days, column="checked"):
    with db.write() as con:
        con.execute(f"UPDATE registry_blocks SET {column}=date({column}, ?)", (f"-{days} days",))


def test_publishers_list_is_saved_and_only_changes_are_asked_for(api, env):
    own = {f"9788382640{n:02d}": ("Miecz", str(n), "20260105") for n in range(1, 6)}
    books = {i + domain._check13(i): b for i, b in own.items()}
    first = next(iter(books))
    seen = lists(env, books)
    got, covered = poland.publisher_lists([first])
    assert len(got) == 5 and covered == {"978838264"} and [s[2] for s in seen] == [0, 2, 4]
    seen.clear()
    assert len(poland.publisher_lists([first])[0]) == 5 and seen == []  # once a day is enough
    age(1)
    with db.read() as con:
        since = con.execute("SELECT date(checked, '-1 day') FROM registry_blocks").fetchone()[0]
    books = {first: ("Miecz", "1", "20270105")}  # its date moved
    seen = lists(env, books)
    got, _ = poland.publisher_lists([first])
    assert seen == [("978838264", since, 0)] and len(got) == 5
    assert next(b for b in got if b["isbn13"] == first)["release_date"] == "2027-01-05"
    age(1), age(poland.FULL_READ, "read_on")
    assert len(poland.publisher_lists([first])[0]) == 1 and seen[-1][1] is None  # read in full, so withdrawn books go


def test_trouble_keeps_the_saved_list(api, env):
    isbn = "9788382643794"
    lists(env, {isbn: BOOKS[isbn]})
    poland.publisher_lists([isbn])
    age(1)

    def down(url):
        raise OSError
    env.setattr(providers, "http_text", down)
    got, covered = poland.publisher_lists([isbn])
    assert [b["isbn13"] for b in got] == [isbn] and covered == {"978838264"}


def test_one_long_list_per_search(api, env):
    a, b = "9788382643794", "9788382571257"
    seen = lists(env, {a: BOOKS[a], b: BOOKS[b]})
    assert poland.publisher_lists([a, b])[1] == {"978838264"} and len(seen) == 1
    assert poland.publisher_lists([a, b])[1] == {"978838264", "978838257"} and len(seen) == 2


def test_series_the_library_does_not_know(polish):
    """Your own ISBN shows the publisher. A light novel is only offered, because the registry seldom says which it is."""
    for isbn, book in {"9788382640019": ("Nowa seria", "1", "20260105"), "9788382640026": ("Nowa seria tom 2", "", "20370105")}.items():
        BOOKS[isbn[:12] + domain._check13(isbn[:12])] = book
    mine = next(i for i, b in BOOKS.items() if b[0] == "Nowa seria")
    try:
        for media, status in (("manga", "applied"), ("light_novel", "choose")):
            s = new_series(polish, title="Nowa seria", media_type=media)
            ok(polish.post("/api/volumes", json={"series_id": s["id"], "number": "1", "isbn13": mine, "release_date": "2026-02-02"}))
            assert ok(polish.post(f"/api/series/{s['id']}/find", json={"auto": True}))["status"] == status
            v = {x["number"]: x for x in ok(polish.get(f"/api/series/{s['id']}"))["volumes"]}
            assert v["1"]["release_date"] == "2026-02-02"  # what you typed wins
            assert set(v) == ({"1", "2"} if media == "manga" else {"1"})
            if media == "manga":  # the daily check follows the same list, and does not add back what you deleted
                ok(polish.delete(f"/api/volumes/{v['2']['id']}"))
                jobs.update_all()
                assert len(ok(polish.get(f"/api/series/{s['id']}"))["volumes"]) == 1
    finally:
        for i in [i for i, b in BOOKS.items() if b[0].startswith("Nowa seria")]:
            del BOOKS[i]


def test_saved_lists_help_when_the_library_has_nothing(api, env):
    isbn = "9788382643794"
    env.setattr(poland.LIBRARY, "rows", lambda title: [])
    lists(env, {isbn: ("Boruto", "26", "20261110")})
    assert poland.search("Boruto") == []  # nothing shows who publishes it
    poland.publisher_lists([isbn])
    assert [list(g["volumes"]) for g in poland.search("Boruto")] == [[26000]] and poland.search("Naruto") == []


def test_certificates_do_not_depend_on_the_computer():
    subjects = [str(c["subject"]) for c in providers.TLS.get_ca_certs()]
    assert any("Certum Trusted Root CA" in s for s in subjects)  # used by e-isbn.pl
    assert providers.TLS.check_hostname and providers.TLS.verify_mode == ssl.CERT_REQUIRED


def test_region_switch_and_links(api):
    s = new_series(api, title="Frieren. U kresu drogi", range="1, 3")
    ok(api.patch(f"/api/volumes/{s['volumes'][0]['id']}", json={"price_paid": 899, "isbn13": "9788382571257"}))
    out = ok(api.put("/api/settings", json={"settings": {"region": "PL"}}))
    assert out["settings"] == {"region": "PL", "auto_lookup": False, "currency": "PLN", "amazon_domain": "amazon.pl", "prices_from": "PL"}
    s = ok(api.get(f"/api/series/{s['id']}"))
    urls = {x["name"]: x["url"] for x in s["volumes"][0]["links"]}
    assert urls == {"Empik": "https://www.empik.com/szukaj/produkt?q=9788382571257",
                    "TaniaKsiazka": "https://www.taniaksiazka.pl/Szukaj/q-9788382571257",
                    "Mangastore": "https://mangastore.pl/szukaj.html?szukaj=9788382571257",
                    "Świat Książki": "https://www.swiatksiazki.pl/search/9788382571257",
                    "Yatta": "https://yatta.pl/katalog.html?katalog_typ=4&szukane=Frieren.%20U%20kresu%20drogi"}
    gap = {x["name"]: x["url"] for x in s["gaps"][0]["links"]}
    assert gap["Empik"].endswith("q=Frieren.%20U%20kresu%20drogi%20tom%202") and gap["Mangastore"].endswith("=Frieren.%20U%20kresu%20drogi")
    assert s["volumes"][0]["currency"] == "GBP"  # money already entered is not relabelled
    ok(api.put("/api/settings", json={"settings": {"region": "XX"}}), 422)
    assert ok(api.put("/api/settings", json={"settings": {"region": "GB"}}))["stores"][0]["key"] == "waterstones"
    for r in links.REGIONS:
        for st in links.default_stores(r):
            links.check_template(st["search_template"], True), links.check_template(st["product_template"], False)


def test_polish_sample(polish):
    ok(polish.post("/api/sample"))
    lib = {s["title"]: s for s in ok(polish.get("/api/series"))}
    assert [g["number"] for g in lib["Frieren. U kresu drogi"]["gaps"]] == ["7"]
    assert all(v["currency"] == "PLN" for s in lib.values() for v in s["volumes"])


def test_google_key_and_desktop(api, env):
    from app import config
    env.setattr(config, "GOOGLE_KEY_FROM_ENV", False)
    env.setattr(config, "GOOGLE_BOOKS_API_KEY", "")
    assert ok(api.put("/api/google-key", json={"key": "abcdefghijkl"}))["google_key"] is True
    assert "abcdefghijkl" not in api.get("/api/export/json").text + api.get("/api/session").text
    assert ok(api.put("/api/google-key", json={"key": ""}))["google_key"] is False
    ok(api.post("/api/quit"), 404)
    env.setattr(config, "DESKTOP", True)
    ok(api.get("/api/overview"), 403)  # Host is 'testserver'
    ok(api.get("/api/overview", headers={"host": "127.0.0.1:8420"}))


def test_sample_skips_series_you_already_have(polish):
    new_series(polish, title="Frieren. U kresu drogi", range="1")
    ok(polish.post("/api/sample"))
    lib = {s["title"]: s for s in ok(polish.get("/api/series"))}
    assert len(lib) == 3 and len(lib["Frieren. U kresu drogi"]["volumes"]) == 1
