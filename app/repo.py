"""Reads and writes for series, volumes, stores and settings."""
import json
import sqlite3
from datetime import date

from . import config, domain, links
from .editions import Editions
from .models import SeriesIn, VolumeIn


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


DEFAULT_SETTINGS = {
    "region": config.DEFAULT_REGION if config.DEFAULT_REGION in links.REGIONS else "PL",
    "auto_lookup": True,
}
DEFAULT_SETTINGS["currency"] = config.DEFAULT_CURRENCY or links.REGIONS[DEFAULT_SETTINGS["region"]]["currency"]
DEFAULT_SETTINGS["amazon_domain"] = links.REGIONS[DEFAULT_SETTINGS["region"]]["amazon"]


PRICE_SOURCES = ("PL", "GB", "both")
DEFAULT_SETTINGS["prices_from"] = DEFAULT_SETTINGS["region"]


def init_defaults(con) -> None:
    if con.execute("SELECT 1 FROM stores").fetchone():  # made before regions existed, when everything was UK
        con.execute("INSERT OR IGNORE INTO settings VALUES ('region','\"GB\"')")
    row = con.execute("SELECT value FROM settings WHERE key='region'").fetchone()
    if row:
        con.execute("INSERT OR IGNORE INTO settings VALUES ('prices_from',?)", (row["value"],))
    for k, v in DEFAULT_SETTINGS.items():
        con.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", (k, json.dumps(v)))
    if not con.execute("SELECT 1 FROM stores").fetchone():
        replace_stores(con, links.default_stores(get_settings(con)["region"]))


# --- settings and stores --------------------------------------------------
def get_settings(con) -> dict:
    out = dict(DEFAULT_SETTINGS)
    out.update({r["key"]: json.loads(r["value"]) for r in con.execute("SELECT * FROM settings") if r["key"] in out})
    return out


def link_context(con) -> dict:
    s = get_settings(con)
    return {"amazon": s["amazon_domain"], "word": links.REGIONS[s["region"]]["word"]}


def update_settings(con, data: dict) -> dict:
    clean = {}
    if "region" in data and data["region"] != get_settings(con)["region"]:
        region = links.REGIONS.get(data["region"])
        if not region:
            raise ValueError("Unknown country")
        # A new country brings its own shops, currency and Amazon site. Prices you entered keep theirs.
        clean = {"region": data["region"], "currency": region["currency"], "amazon_domain": region["amazon"],
                 "prices_from": data["region"]}
        if "stores" not in data:
            replace_stores(con, links.default_stores(data["region"]))
    if "currency" in data:
        cur = str(data["currency"]).strip().upper()
        if len(cur) != 3 or not (cur.isascii() and cur.isalpha()):
            raise ValueError("Use a three-letter currency code such as GBP")
        clean["currency"] = cur
    if "amazon_domain" in data:
        if data["amazon_domain"] not in links.AMAZON_DOMAINS:
            raise ValueError("Unknown Amazon region")
        clean["amazon_domain"] = data["amazon_domain"]
    if "prices_from" in data:
        if data["prices_from"] not in PRICE_SOURCES:
            raise ValueError("Unknown price source")
        clean["prices_from"] = data["prices_from"]
    if clean.get("prices_from", get_settings(con)["prices_from"]) != get_settings(con)["prices_from"]:
        # Prices from the old shops no longer apply. Cover prices and what you paid are not touched.
        con.execute("UPDATE volumes SET shop_price=NULL, shop_currency=NULL, shop_name=NULL, shop_url=NULL, shop_stock=NULL, shop_checked=NULL")
    if "auto_lookup" in data:
        clean["auto_lookup"] = data["auto_lookup"] is True
    for k, v in clean.items():
        con.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, json.dumps(v)))
    return get_settings(con)


def get_stores(con) -> list[dict]:
    return [dict(r, enabled=bool(r["enabled"])) for r in con.execute("SELECT * FROM stores ORDER BY position, id")]


def replace_stores(con, stores: list[dict]) -> list[dict]:
    """The list as given becomes the store list, in that order."""
    rows, keys = [], set()
    for i, s in enumerate(stores):
        name = str(s.get("name") or "").strip()
        if not name:
            raise ValueError("Every store needs a name")
        base = str(s.get("key") or "").strip() or "".join(
            c if c.isascii() and c.isalnum() else "-" for c in name.lower()).strip("-") or "store"
        key, n = base, 2
        while key in keys:
            key, n = f"{base}-{n}", n + 1
        keys.add(key)
        try:
            search = links.check_template(str(s.get("search_template") or ""), True)
            product = links.check_template(str(s.get("product_template") or ""), False)
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from None
        rows.append((key, name, int(s.get("enabled") is not False), i, search, product))
    con.execute("DELETE FROM stores")
    con.executemany(
        "INSERT INTO stores (key,name,enabled,position,search_template,product_template) VALUES (?,?,?,?,?,?)", rows)
    return get_stores(con)


# --- library --------------------------------------------------------------
def _cover(name):
    return f"/api/covers/{name}" if name else None


def is_single(series: dict) -> bool:
    """One book on its own, not a numbered series."""
    return series["total_volumes"] == 1 and series["status"] == "completed"


def volume_links(series, volume, stores, where):
    if series["media_type"] == "audiobook":
        return links.audiobook(volume, series["title"], is_single(series), stores)
    if series["media_type"] == "other" and volume.get("title"):
        return links.build(volume, volume["title"], True, stores, where)
    return links.build(volume, series["title"], is_single(series), stores, where)


def _audio_cover(v, editions, series_file):
    if not v["cover"]:
        v["cover"] = _cover(editions.fallback(v["series_id"], v["number_milli"], series_file))
        v["cover_fallback"] = bool(v["cover"])


def volume_out(row, series: dict, stores: list[dict], where: dict) -> dict:
    v = dict(row)
    v["store_urls"] = json.loads(v["store_urls"])
    v["side_story"] = bool(v["side_story"])
    v["number"] = domain.format_number(v["number_milli"])
    v["links"] = volume_links(series, v, stores, where)
    v["cover"] = _cover(v.pop("cover_file"))
    v.pop("auto_date", None), v.pop("cover_checked", None)
    shop = {k: v.pop(f"shop_{k}", None) for k in ("price", "currency", "name", "url", "stock", "checked")}
    v["shop"] = {**shop, "stock": bool(shop["stock"])} if shop["price"] is not None else None
    if v["shop"]:  # the shop's own page beats a search for it
        for link in v["links"]:
            if link["key"] == "swiat-ksiazki" and link["kind"] != "saved":
                link.update(url=shop["url"], kind="product")
    v.pop("created_at"), v.pop("updated_at")
    return v


def virtual_volume(series: dict, milli: int, stores, where) -> dict:
    """A volume we know should exist but that has no record yet."""
    return {
        "volume_id": None, "series_id": series["id"], "number": domain.format_number(milli), "number_milli": milli,
        "links": volume_links(series, {"number_milli": milli}, stores, where),
    }


def money_by_currency(volumes: list[dict]) -> list[dict]:
    """Currencies are never added together."""
    out: dict[str, dict] = {}
    for v in volumes:
        row = out.setdefault(v["currency"], {"currency": v["currency"], "spent": 0, "committed": 0})
        if v["status"] == "owned" and v["price_paid"] is not None:
            row["spent"] += v["price_paid"]
        elif v["status"] == "preorder":
            row["committed"] += preorder_cost(v) or 0
    return [r for r in out.values() if r["spent"] or r["committed"]]


def preorder_cost(v: dict) -> int | None:
    return v["price_paid"] if v["price_paid"] is not None else v["rrp"]


def series_out(row, volume_rows, stores, where, hidden=(), editions=None) -> dict:
    s = dict(row)
    s["hidden"] = [domain.format_number(n) for n in sorted(hidden)]
    s["is_sample"], s["auto_update"] = bool(s["is_sample"]), bool(s["auto_update"])
    src = json.loads(s["source"]) if s["source"] else None
    s["source"] = src and {"provider": {"wikipedia": "Wikipedia", "google": "Google Books", "audiosilo": "AudioSilo Meta"}.get(
                               src["provider"], "the National Library of Poland and e-ISBN"),
                           "page": (src["pages"] or [""])[0], "name": src["name"] or src["base"], "checked": src["checked"]}
    if src and src["provider"] == "audiosilo":
        s["source"].update(slug=src["slug"], audible=src.get("audible"), changes=src.get("changes", []))
    vols = [volume_out(v, s, stores, where) for v in volume_rows]
    main, sides = [], []
    for v in vols:
        (sides if v["side_story"] else main).append((v["number_milli"], v["status"]))
    p = domain.progress(main, s["total_volumes"], audiobook=s["media_type"] == "audiobook",
                        side_stories=tuple(sides))
    by_number: dict[int, dict] = {}
    for v in vols:
        by_number.setdefault(v["number_milli"], v)
    gaps = []
    for n in p.gaps:
        gap = virtual_volume(s, n, stores, where)
        if n in by_number:
            gap["volume_id"], gap["links"] = by_number[n]["id"], by_number[n]["links"]
        gaps.append(gap)
    own = s.pop("cover_file")
    s["cover"] = _cover(own) or next((v["cover"] for v in vols if v["cover"]), None)
    if editions and s["id"] in editions.groups:
        s["edition_group"], s["group_title"] = editions.groups[s["id"]]
    if editions and s["media_type"] == "audiobook":
        for v in vols:
            _audio_cover(v, editions, own)
        s["next_cover"] = _cover(editions.fallback(s["id"], p.next_number, own))
        s["cover"] = s["cover"] or next((v["cover"] for v in vols if v["cover"]), None) or s["next_cover"]
    s["cover_fallback"] = bool(s["cover"] and not own)
    s["volumes"] = vols
    s["single"] = is_single(s)
    s["money"] = money_by_currency(vols)
    s["gaps"] = gaps
    s["progress"] = {
        "owned": p.owned_main, "extras": p.owned_extra, "target": p.target, "target_known": p.target_known,
        "percent": min(100, p.owned_main * 100 // p.target) if p.target else 0, "next_number_milli": p.next_number,
    }
    if p.side_slots:
        s["progress"]["side_slots"] = p.side_slots
    if p.split:
        s["progress"]["split"] = {str(n): status for n, status in p.split.items()}
    return s


def library(con) -> list[dict]:
    stores, where = get_stores(con), link_context(con)
    vols: dict[int, list] = {}
    for v in con.execute("SELECT * FROM volumes ORDER BY series_id, number_milli, format DESC"):
        vols.setdefault(v["series_id"], []).append(v)
    hidden: dict[int, list] = {}
    for h in con.execute("SELECT * FROM hidden_releases"):
        hidden.setdefault(h["series_id"], []).append(h["number_milli"])
    rows = con.execute("SELECT * FROM series ORDER BY title COLLATE NOCASE, id").fetchall()
    editions = Editions(sorted(rows, key=lambda s: s["id"]), (v for group in vols.values() for v in group))
    return [series_out(s, vols.get(s["id"], []), stores, where, hidden.get(s["id"], ()), editions)
            for s in rows]


def get_series(con, sid: int) -> dict:
    row = con.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
    if not row:
        raise NotFound("That series no longer exists")
    vols = con.execute("SELECT * FROM volumes WHERE series_id=? ORDER BY number_milli, format DESC", (sid,)).fetchall()
    hidden = [r[0] for r in con.execute("SELECT number_milli FROM hidden_releases WHERE series_id=?", (sid,))]
    return series_out(row, vols, get_stores(con), link_context(con), hidden, Editions.load(con))


def get_volume(con, vid: int) -> dict:
    row = con.execute("SELECT v.*, s.title AS st, s.status AS ss, s.total_volumes AS sn, s.media_type AS sm, s.cover_file AS art FROM volumes v JOIN series s ON s.id=v.series_id WHERE v.id=?",
                      (vid,)).fetchone()
    if not row:
        raise NotFound("That volume no longer exists")
    v = dict(row)
    series = {"title": v.pop("st"), "status": v.pop("ss"), "total_volumes": v.pop("sn"), "media_type": v.pop("sm")}
    series_file = v.pop("art")
    result = volume_out(v, series, get_stores(con), link_context(con))
    if series["media_type"] == "audiobook" and not result["cover"]:
        _audio_cover(result, Editions.load(con), series_file)
    return result


# --- writes ---------------------------------------------------------------
TOUCH = "updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')"


def _insert(con, table, values: dict) -> int:
    cols = ",".join(values)
    return con.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' * len(values))})",
                       list(values.values())).lastrowid


def _update(con, table, row_id, values: dict) -> None:
    sets = ",".join(f"{k}=?" for k in values)
    con.execute(f"UPDATE {table} SET {sets},{TOUCH} WHERE id=?", [*values.values(), row_id])


def save_series(con, data: dict, sid: int | None = None, is_sample=False) -> int:
    if sid is not None:
        row = con.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
        if not row:
            raise NotFound("That series no longer exists")
        data = {**dict(row), **data}
    values = SeriesIn.model_validate(data).model_dump()
    try:
        if sid is None:
            return _insert(con, "series", {**values, "is_sample": int(is_sample)})
        if (row["media_type"] == "audiobook") != (values["media_type"] == "audiobook"):
            values["source"] = None
        _update(con, "series", sid, values)
        return sid
    except sqlite3.IntegrityError:
        raise Conflict(f"'{values['title']}' is already in your library") from None


def _volume_values(data: dict) -> dict:
    values = VolumeIn.model_validate(data).model_dump(mode="json")
    values["store_urls"] = json.dumps(values["store_urls"])
    return values


def save_volume(con, data: dict, vid: int | None = None) -> int:
    """Create, or partially update when vid is given."""
    data = dict(data)
    if data.get("number") not in (None, ""):
        data["number_milli"] = domain.parse_number(data["number"])
    if vid is not None:
        row = con.execute("SELECT * FROM volumes WHERE id=?", (vid,)).fetchone()
        if not row:
            raise NotFound("That volume no longer exists")
        old = dict(row)
        old["store_urls"] = json.loads(old["store_urls"])
        # Changing one ISBN must not leave the other one behind.
        if "isbn13" in data and "isbn10" not in data:
            old["isbn10"] = None
        if "isbn10" in data and "isbn13" not in data:
            old["isbn13"] = None
        data = {**old, **data}
    elif not con.execute("SELECT 1 FROM series WHERE id=?", (data.get("series_id"),)).fetchone():
        raise NotFound("That series no longer exists")
    data["currency"] = str(data.get("currency") or get_settings(con)["currency"]).upper()
    if "number_milli" not in data:
        raise ValueError("Enter a volume number")
    values = _volume_values(data)
    try:
        if vid is None:
            return _insert(con, "volumes", {"series_id": data["series_id"], **values})
        if values["release_date"] != old["release_date"]:  # you typed it, so Shelf no longer changes it
            values["auto_date"] = None
        _update(con, "volumes", vid, values)
        if values["isbn13"] != old["isbn13"]:  # a price belongs to one edition
            con.execute("UPDATE volumes SET shop_price=NULL, shop_url=NULL, shop_checked=NULL, cover_checked=NULL WHERE id=?", (vid,))
        return vid
    except sqlite3.IntegrityError:
        raise Conflict(f"Volume {domain.format_number(values['number_milli'])} ({values['format']}) "
                       "is already in this series") from None


def isbns_of(con, sid: int) -> list[str]:
    """Newest volume first."""
    return [r[0] for r in con.execute(
        "SELECT isbn13 FROM volumes WHERE series_id=? AND isbn13 IS NOT NULL ORDER BY number_milli DESC", (sid,))]


def find_volume(con, sid: int, milli: int, fmt: str):
    return con.execute("SELECT * FROM volumes WHERE series_id=? AND number_milli=? AND format=?",
                       (sid, milli, fmt)).fetchone()


def add_range(con, sid: int, data: dict) -> dict:
    """Add many volumes at once, optionally with an ISBN each: {range, isbns: {"1": "978..."}, status, ...}.

    Volumes already there are left alone, except that a missing ISBN is filled in.
    """
    shared = {k: data[k] for k in ("format", "status", "price_paid", "rrp", "currency", "purchase_date",
                                   "purchased_from", "side_story") if k in data}
    given = data.get("isbns") or {}
    if not isinstance(given, dict):
        raise ValueError("ISBNs must be listed by volume number")
    isbns = {domain.parse_number(n): str(code).strip() for n, code in given.items() if str(code or "").strip()}
    numbers = domain.parse_ranges(str(data.get("range") or ""))
    fmt, report = shared.get("format") or "physical", {"added": 0, "skipped": 0, "isbns": 0}
    for n in numbers:
        old, code = find_volume(con, sid, n, fmt), isbns.get(n)
        if code:
            s = domain.clean_isbn(code)
            if not (domain.valid13(s) or domain.valid10(s)):
                raise ValueError(f"Volume {domain.format_number(n)}: '{code[:20]}' is not a valid ISBN. Check for a mistyped digit")
        if old:
            report["skipped"] += 1
            if code and not old["isbn13"]:
                save_volume(con, {"isbn13": code}, old["id"])
                report["isbns"] += 1
            continue
        save_volume(con, {**shared, "series_id": sid, "number_milli": n, "isbn13": code})
        report["added"] += 1
    return report


def purchase(con, data: dict) -> int:
    """Mark a volume as bought. Works for recorded volumes and for bare gaps."""
    fields = {k: data[k] for k in ("price_paid", "currency", "purchased_from", "isbn13") if k in data}
    fields["status"] = "owned"
    fields["purchase_date"] = data.get("purchase_date") or date.today().isoformat()
    vid = data.get("volume_id")
    if vid is None:
        milli = domain.parse_number(data.get("number"))
        fmt = data.get("format") or "physical"
        row = find_volume(con, data.get("series_id"), milli, fmt)
        if not row:
            return save_volume(con, {**fields, "series_id": data.get("series_id"), "number_milli": milli, "format": fmt})
        vid = row["id"]
    return save_volume(con, fields, vid)


def purchase_series(con, sid: int, data: dict) -> int:
    """Change only ownership for the exact set of records confirmed in the drawer."""
    ids = data.get("volume_ids")
    include = data.get("include_upcoming", False)
    if (not isinstance(ids, list) or not ids or any(type(i) is not int for i in ids)
            or len(ids) != len(set(ids)) or type(include) is not bool):
        raise ValueError("Confirm the volumes to mark as bought")
    if not con.execute("SELECT 1 FROM series WHERE id=?", (sid,)).fetchone():
        raise NotFound("That series no longer exists")
    rows = con.execute(
        "SELECT id FROM volumes WHERE series_id=? AND status!='owned' "
        "AND (? OR (status!='preorder' AND (release_date IS NULL OR release_date<=?)))",
        (sid, include, date.today().isoformat()))
    if {row["id"] for row in rows} != set(ids):
        raise Conflict("The series changed. Reload it and review the volumes again.")
    con.executemany(f"UPDATE volumes SET status='owned', {TOUCH} WHERE series_id=? AND id=?",
                    [(sid, vid) for vid in ids])
    return len(ids)


def hide_release(con, sid: int, number, hidden: bool) -> None:
    """Keep one volume out of Upcoming, or bring it back. It need not be recorded yet."""
    if not con.execute("SELECT 1 FROM series WHERE id=?", (sid,)).fetchone():
        raise NotFound("That series no longer exists")
    con.execute("INSERT OR IGNORE INTO hidden_releases VALUES (?,?)" if hidden else
                "DELETE FROM hidden_releases WHERE series_id=? AND number_milli=?", (sid, domain.parse_number(number)))


def delete(con, table: str, row_id: int) -> None:
    assert table in ("series", "volumes")
    if table == "volumes":
        # SQLite can reuse a deleted ID. Retain the position as seen, without a live binding.
        row = con.execute("SELECT s.id, s.source FROM series s JOIN volumes v ON s.id=v.series_id "
                          "WHERE v.id=? AND s.media_type='audiobook' AND s.source IS NOT NULL", (row_id,)).fetchone()
        if row:
            source = json.loads(row["source"])
            for binding in source.get("recordings", {}).values():
                if binding[2] == row_id:
                    binding[2] = None
            con.execute("UPDATE series SET source=? WHERE id=?", (json.dumps(source), row["id"]))
    if not con.execute(f"DELETE FROM {table} WHERE id=?", (row_id,)).rowcount:
        raise NotFound("Already deleted")


def set_cover(con, table: str, row_id: int, name: str | None) -> None:
    assert table in ("series", "volumes")
    if not con.execute(f"UPDATE {table} SET cover_file=?,{TOUCH} WHERE id=?", (name, row_id)).rowcount:
        raise NotFound("That item no longer exists")


def covers_in_use(con) -> set[str]:
    return {r[0] for r in con.execute(
        "SELECT cover_file FROM series WHERE cover_file IS NOT NULL "
        "UNION SELECT cover_file FROM volumes WHERE cover_file IS NOT NULL")}
