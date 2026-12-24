"""Current prices, cover prices and pictures from shops whose sites let programs search their catalogue.

Poland: Swiat Ksiazki, which sells Polish books and English imports. Asked by ISBN, ten at a time.
United Kingdom: Travelling Man (manga and comics) and Books2Door (all kinds). Asked by ISBN; the cheaper one is kept.
"""
import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal, InvalidOperation

from . import db, domain, providers, repo
from .wiki import fold

SHOP = "Świat Książki"
SITE = "https://www.swiatksiazki.pl/"
BATCH = 10
FIELDS = ("items{name url_key url_suffix stock_status small_image{url} "
          "price_range{minimum_price{final_price{value currency}regular_price{value}}}}")
STOP = {"the", "and", "tom", "vol", "volume", "czesc", "wydanie", "oraz"}


class Shop(providers.Provider):
    name = SHOP

    def offers(self, isbns: tuple[str, ...]) -> dict[str, list[dict]]:
        query = "{" + " ".join(f'b{i}:products(search:"{s}",pageSize:3){{{FIELDS}}}' for i, s in enumerate(isbns)) + "}"
        data = providers.http_json(SITE + "graphql", {"query": query}).get("data") or {}
        return {s: (data.get(f"b{i}") or {}).get("items") or [] for i, s in enumerate(isbns)}

    def by_title(self, titles: tuple[str, ...]) -> list[list[dict]]:
        query = "{" + " ".join(f'b{i}:products(search:{json.dumps(t)},pageSize:8){{{FIELDS}}}' for i, t in enumerate(titles)) + "}"
        data = providers.http_json(SITE + "graphql", {"query": query}).get("data") or {}
        return [(data.get(f"b{i}") or {}).get("items") or [] for i in range(len(titles))]


SOURCE = Shop()


def picture(product: dict) -> str | None:
    image = ((product.get("small_image") or {}).get("url") or "").split("?")[0]
    return image if image.startswith("https://cdn.swiatksiazki.pl/") and "placeholder" not in image else None


def _words(text: str) -> set[str]:
    return {w for w in fold(text).split() if (len(w) > 2 and w not in STOP and not w.isdigit())}


def same_book(product: str, title: str, number: str | None, volume_title: str = "") -> bool:
    """The shop answers an ISBN it does not stock with unrelated books, so the name has to agree too."""
    if re.search(r"e-?book|audiobook|\bmp3\b", product, re.I):
        return False
    have = _words(product)

    def agrees(name: str) -> bool:
        want = _words(name)
        if not want:  # e.g. "1984" or "It"
            return fold(name) in (fold(product), " ".join(fold(product).split()[:len(fold(name).split())]))
        return bool(have) and len(want & have) >= 0.75 * min(len(want), len(have))

    if volume_title and agrees(volume_title):
        return True
    if not agrees(title):
        return False
    if number is None:
        return True
    # The shop writes "#7", "Tom 7", "Vol. 7" or "07"
    numbers = [m.lstrip("0") or "0" for m in re.findall(r"\d+(?:\.\d+)?", product.replace(",", "."))]
    return number in numbers if numbers else number == "1"


def _minor(value) -> int | None:
    try:
        n = int((Decimal(str(value)) * 100).to_integral_value())
        return n if 0 < n < 10**7 else None
    except (InvalidOperation, ValueError):
        return None


def _polish_offers(books: dict[str, dict]) -> dict[str, dict]:
    out, isbns = {}, list(books)
    for i in range(0, len(isbns), BATCH):
        for isbn, items in SOURCE.call("offers", tuple(isbns[i:i + BATCH])).items():
            b = books[isbn]
            for p in items:
                if not same_book(p.get("name") or "", b.get("title") or "", b.get("number"), b.get("volume_title") or ""):
                    continue
                price = (p.get("price_range") or {}).get("minimum_price") or {}
                final = price.get("final_price") or {}
                now = _minor(final.get("value"))
                if now is None or not re.fullmatch(r"[\w-]+", p.get("url_key") or ""):
                    continue
                out[isbn] = {
                    "price": now, "rrp": _minor((price.get("regular_price") or {}).get("value")), "currency": final.get("currency") or "PLN",
                    "in_stock": p.get("stock_status") == "IN_STOCK", "shop": SHOP, "url": f"{SITE}{p['url_key']}{p.get('url_suffix') or '.html'}",
                    "cover_url": picture(p)}
                break
    return out


class UkShop(providers.Provider):
    """A UK bookshop on Shopify. Its search-as-you-type answers an exact ISBN, or nothing if it has no such book."""

    def __init__(self, name: str, site: str):
        super().__init__()
        self.name, self.site = name, site

    def offer(self, isbn: str) -> dict | None:
        query = urllib.parse.urlencode({"q": isbn, "resources[type]": "product", "resources[limit]": 5,
                                        "resources[options][fields]": "variants.barcode,variants.sku"})
        # The cookie keeps prices in pounds wherever the server is.
        found = providers.http_json(f"{self.site}/search/suggest.json?{query}", headers={"Cookie": "localization=GB; cart_currency=GBP"})
        offers = []
        for p in found["resources"]["results"]["products"]:
            price, path = _minor(p.get("price")), (p.get("url") or "").split("?")[0]
            if price is None or not re.fullmatch(r"/products/[\w%-]+", path) or re.search(r"damaged|second.?hand|\bused\b", p.get("title") or "", re.I):
                continue
            rrp, image = _minor(p.get("compare_at_price_max")), (p.get("image") or "").split("?")[0]
            offers.append({"price": price, "rrp": rrp if rrp and rrp >= price else None, "currency": "GBP", "in_stock": p.get("available") is True,
                           "shop": self.name, "url": self.site + path,
                           "cover_url": image + "?width=600" if image.startswith("https://cdn.shopify.com/") else None})
        return best(offers)


UK_SHOPS = [UkShop("Travelling Man", "https://travellingman.com"), UkShop("Books2Door", "https://www.books2door.com")]


def best(offers: list[dict]) -> dict | None:
    """The cheapest one you can buy now, with a picture and cover price from another if it has none."""
    if not offers:
        return None
    offers = sorted(offers, key=lambda o: (not o["in_stock"], o["price"]))
    return {**offers[0], **{k: next((o[k] for o in offers if o[k]), None) for k in ("cover_url", "rrp")}}


def _uk_offers(isbns: list[str]) -> tuple[dict[str, dict], set[str], str]:
    def ask(shop):
        out = {}
        for n, isbn in enumerate(isbns):
            if n:
                time.sleep(0.25)
            try:
                out[isbn] = shop.call("offer", isbn)
            except providers.Unavailable as e:
                return out, str(e)
        return out, ""

    with ThreadPoolExecutor(len(UK_SHOPS)) as pool:
        answers = list(pool.map(ask, UK_SHOPS))
    offers = {i: o for i in isbns if (o := best([a[i] for a, _ in answers if a.get(i)]))}
    unsure = {i for i in isbns if i not in offers and any(i not in a for a, _ in answers)}
    return offers, unsure, "; ".join(p for _, p in answers if p)


def look_up(books: list[dict], where: str) -> tuple[dict[str, dict], set[str], str]:
    """books: [{isbn13, title, number, volume_title}]; where: PL, GB or both.

    -> ({isbn13: offer}, ISBNs that could not be asked about everywhere, a problem to report or '')
    With both, Polish editions are priced in Poland and everything else in the UK.
    """
    wanted = {b["isbn13"]: b for b in books if domain.valid13(b.get("isbn13") or "")}
    polish = {i for i in wanted if i.startswith("97883")}
    offers, unsure, problems = {}, set(), []
    if at_home := {i: b for i, b in wanted.items() if where == "PL" or (where == "both" and i in polish)}:
        try:
            offers = _polish_offers(at_home)
        except providers.Unavailable as e:
            unsure |= set(at_home)
            problems.append(str(e))
    if where != "PL" and (abroad := [i for i in wanted if i not in polish]):  # UK shops do not sell Polish editions
        found, missed, problem = _uk_offers(abroad)
        offers |= found
        unsure |= missed
        problems += [problem] if problem else []
    return offers, unsure, "; ".join(problems)


def save(rows: list[dict], offers: dict[str, dict]) -> int:
    """Store what was found. Fills a blank cover price, and never touches what you paid."""
    today, found = date.today().isoformat(), 0
    with db.write() as con:
        for r in rows:
            o = offers.get(r["isbn13"])
            # The ISBN is part of the condition in case you changed it while the shop was being asked.
            where = (r["id"], r["isbn13"])
            if not o:
                con.execute("UPDATE volumes SET shop_price=NULL, shop_currency=NULL, shop_name=NULL, shop_url=NULL, shop_stock=NULL, "
                            "shop_checked=? WHERE id=? AND isbn13=?", (today, *where))
                continue
            found += con.execute(
                "UPDATE volumes SET shop_price=?, shop_currency=?, shop_name=?, shop_url=?, shop_stock=?, shop_checked=? "
                "WHERE id=? AND isbn13=?", (o["price"], o["currency"], o["shop"], o["url"], int(o["in_stock"]), today, *where)).rowcount
            con.execute("UPDATE volumes SET currency=? WHERE id=? AND isbn13=? AND price_paid IS NULL AND rrp IS NULL", (o["currency"], *where))
            con.execute("UPDATE volumes SET rrp=? WHERE id=? AND isbn13=? AND rrp IS NULL AND currency=?", (o["rrp"], *where, o["currency"]))
    return found


def due(con, series_id: int | None = None) -> list[dict]:
    """What to ask about: all of one series, or every book you still want."""
    rows = con.execute(
        "SELECT v.id, v.isbn13, v.number_milli, v.title AS volume_title, v.cover_file, s.title, s.status, s.total_volumes "
        "FROM volumes v JOIN series s ON s.id=v.series_id WHERE v.isbn13 IS NOT NULL AND v.format='physical' "
        "AND (s.id=?1 OR (?1 IS NULL AND v.status!='owned' AND (s.status!='dropped' OR v.status='preorder'))) ORDER BY s.title, v.number_milli",
        (series_id,))
    return [{**dict(r), "number": None if repo.is_single(r) else domain.format_number(r["number_milli"])} for r in rows]
