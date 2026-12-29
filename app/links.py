"""Bookseller link builder. Templates are user-editable in Settings."""
import re
from urllib.parse import quote, urlsplit

from .domain import format_number

PLACEHOLDERS = {"isbn", "isbn13", "isbn10", "asin", "query", "title_query", "series", "amazon"}
AMAZON_DOMAINS = [
    "amazon.pl", "amazon.co.uk", "amazon.com", "amazon.ie", "amazon.de", "amazon.fr", "amazon.it", "amazon.es",
    "amazon.nl", "amazon.ca", "amazon.com.au", "amazon.co.jp",
]

# Where you buy: currency, Amazon site, the word before a volume number, and the starting list of shops.
# Shops are (key, name, enabled, search link, product link).
REGIONS = {
    "PL": {"name": "Poland", "currency": "PLN", "amazon": "amazon.pl", "word": "tom", "stores": [
        ("empik", "Empik", 1, "https://www.empik.com/szukaj/produkt?q={query}", ""),
        ("taniaksiazka", "TaniaKsiazka", 1, "https://www.taniaksiazka.pl/Szukaj/q-{query}", ""),
        ("mangastore", "Mangastore", 1, "https://mangastore.pl/szukaj.html?szukaj={series}",
         "https://mangastore.pl/szukaj.html?szukaj={isbn}"),
        ("yatta", "Yatta", 1, "https://yatta.pl/katalog.html?katalog_typ=4&szukane={series}", ""),
        ("bonito", "Bonito", 0, "https://bonito.pl/szukaj/?szukaj={title_query}", ""),
        ("swiat-ksiazki", "Świat Książki", 1, "https://www.swiatksiazki.pl/search/{query}", ""),
        ("allegro", "Allegro", 0, "https://allegro.pl/listing?string={query}", ""),
        ("amazon", "Amazon", 0, "https://www.{amazon}/s?k={query}", ""),
    ]},
    "GB": {"name": "United Kingdom", "currency": "GBP", "amazon": "amazon.co.uk", "word": "Vol", "stores": [
        ("waterstones", "Waterstones", 1, "https://www.waterstones.com/books/search/term/{query}", ""),
        ("blackwells", "Blackwell's", 1, "https://blackwells.co.uk/bookshop/search/?keyword={query}", ""),
        ("amazon", "Amazon", 1, "https://www.{amazon}/s?k={query}", "https://www.{amazon}/dp/{asin}"),
        ("travelling-man", "Travelling Man", 1, "https://travellingman.com/search?q={query}", ""),
        ("books2door", "Books2Door", 1, "https://www.books2door.com/search?q={query}", ""),
        ("forbidden-planet", "Forbidden Planet", 0, "https://forbiddenplanet.com/catalog/?q={title_query}", ""),
        ("bookshop-org", "Bookshop.org", 0, "https://uk.bookshop.org/search?keywords={query}", ""),
        ("wordery", "Wordery", 0, "https://wordery.com/search?term={query}", ""),
        ("kindle", "Kindle", 0, "https://www.{amazon}/s?k={title_query}&i=digital-text", ""),
    ]},
}


def default_stores(region: str) -> list[dict]:
    return [dict(key=k, name=n, enabled=bool(e), search_template=s, product_template=p)
            for k, n, e, s, p in REGIONS[region]["stores"]]


def is_web_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


def check_template(template: str, required: bool) -> str:
    template = template.strip()
    if not template:
        if required:
            raise ValueError("A search link is required")
        return ""
    unknown = set(re.findall(r"\{([^{}]*)\}", template)) - PLACEHOLDERS
    if unknown:
        raise ValueError("Unknown placeholder: " + ", ".join("{%s}" % u for u in sorted(unknown)))
    probe = re.sub(r"\{[^{}]*\}", "x", template)
    if not is_web_url(probe) or re.search(r"[\s{}<>\"]", probe):
        raise ValueError("Links must be full http:// or https:// addresses")
    return template


def _fill(template: str, values: dict) -> str | None:
    """None when the template needs something this volume does not have."""
    names = re.findall(r"\{([^{}]*)\}", template)
    if any(not values.get(n) for n in names):
        return None
    return re.sub(r"\{([^{}]*)\}", lambda m: quote(values[m[1]], safe="." if m[1] == "amazon" else ""), template)


def audiobook(volume: dict, series_title: str, single: bool, stores: list[dict]) -> list[dict]:
    """Audible UK for recordings, plus any enabled links explicitly saved by the user."""
    saved = volume.get("store_urls") or {}
    asin = volume.get("asin")
    if saved.get("audible-uk"):
        url, kind = saved["audible-uk"], "saved"
    elif asin:
        url, kind = "https://www.audible.co.uk/pd/" + asin, "product"
    else:
        title = (volume.get("title") or "").strip()
        if not title or title.casefold() == series_title.strip().casefold():
            title = series_title if single else f"{series_title} Vol. {format_number(volume['number_milli'])}"
        url, kind = "https://www.audible.co.uk/search?keywords=" + quote(title, safe=""), "search"
    out = [{"key": "audible-uk", "name": "Search Audible UK" if kind == "search" else "Audible UK",
            "kind": kind, "url": url}]
    for store in stores:
        key = store["key"]
        if store["enabled"] and key != "audible-uk" and saved.get(key) and saved[key] != url:
            out.append({"key": key, "name": store["name"], "kind": "saved", "url": saved[key]})
    return out


def build(volume: dict, series_title: str, single: bool, stores: list[dict], where: dict) -> list[dict]:
    """One link per enabled store: saved URL, else product page, else search."""
    title_query = series_title if single else f"{series_title} {where['word']} {format_number(volume['number_milli'])}"
    isbn = volume.get("isbn13") or volume.get("isbn10")
    values = {
        "isbn": isbn,
        "isbn13": volume.get("isbn13"),
        "isbn10": volume.get("isbn10"),
        # A print book's ASIN is its ISBN-10. Kindle editions have their own, so never guess those.
        "asin": volume.get("asin") or (volume.get("isbn10") if volume.get("format") != "digital" else None),
        "query": isbn or title_query,
        "title_query": title_query,
        "series": series_title,
        "amazon": where["amazon"],
    }
    saved = volume.get("store_urls") or {}
    out = []
    for s in stores:
        if not s["enabled"]:
            continue
        url, kind = saved.get(s["key"]), "saved"
        if not url and s["product_template"]:
            url, kind = _fill(s["product_template"], values), "product"
        if not url:
            url, kind = _fill(s["search_template"], values), "search"
        if not url:  # e.g. an {isbn13}-only search template on a volume with no ISBN
            continue
        name = s["name"]
        if s["key"] == "amazon" and name == "Amazon":
            name = {"amazon.co.uk": "Amazon UK", "amazon.com": "Amazon US", "amazon.pl": "Amazon.pl"}.get(where["amazon"], "Amazon")
        out.append({"key": s["key"], "name": name, "url": url, "kind": kind})
    return out
