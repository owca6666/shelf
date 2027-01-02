"""Dashboard totals and the release radar, computed from repo.library()."""
from datetime import date, timedelta

from . import domain
from .repo import preorder_cost, virtual_volume

MEDIA = ("light_novel", "manga", "other", "audiobook")
RECENT = 90  # days a release counts as recent


def _bucket(volumes: list[dict]) -> dict:
    priced = [v["price_paid"] for v in volumes if v["price_paid"] is not None]
    return {"count": len(volumes), "spent": sum(priced), "average": domain.average(sum(priced), len(priced))}


def _follows(s: dict, v: dict) -> bool:
    """Is this volume worth announcing? Finished and dropped series are over, unless you pre-ordered from them.

    A book on its own is saved as a completed series of one, so it still counts.
    """
    return v["status"] == "preorder" or (
        v["status"] != "owned" and s["status"] != "dropped" and (s["status"] != "completed" or s["single"]))


SEPARATE = ("spent", "average", "owned_count", "unpriced_count", "preorders", "other_currencies", "by_format", "completion", "upcoming_count")


def stats(library: list[dict], currency: str, today: date) -> dict:
    """Totals for everything, then for books and audiobooks apart, as the dashboard shows them."""
    out = _totals(library, currency, today)
    for name, audio in (("books", False), ("audiobooks", True)):
        part = [s for s in library if (s["media_type"] == "audiobook") == audio]
        totals = _totals(part, currency, today)
        out[name] = {"titles": len(part), **{k: totals[k] for k in SEPARATE}}
    return out


def _totals(library: list[dict], currency: str, today: date) -> dict:
    """Headline money figures cover `currency` only; other currencies are listed separately."""
    rows = [(s, v) for s in library for v in s["volumes"]]
    owned_all = [(s, v) for s, v in rows if v["status"] == "owned"]
    owned = [(s, v) for s, v in owned_all if v["currency"] == currency]
    pre_all = [v for _, v in rows if v["status"] == "preorder"]
    pre = [v for v in pre_all if v["currency"] == currency]

    others: dict[str, dict] = {}
    for _, v in rows:
        if v["currency"] == currency or v["status"] not in ("owned", "preorder"):
            continue
        o = others.setdefault(v["currency"], {"currency": v["currency"], "spent": 0, "committed": 0})
        o["spent" if v["status"] == "owned" else "committed"] += (
            v["price_paid"] if v["status"] == "owned" else preorder_cost(v)) or 0

    months: dict[str, dict] = {}
    undated = 0
    for s, v in owned:
        if not v["price_paid"]:
            continue
        if not v["purchase_date"]:
            undated += v["price_paid"]
            continue
        m = months.setdefault(v["purchase_date"][:7], dict.fromkeys((*MEDIA, "count"), 0))
        m[s["media_type"]] += v["price_paid"]
        m["count"] += 1

    tracked = [s for s in library if s["status"] != "dropped" and s["progress"]["target"]]
    have = sum(min(s["progress"]["owned"], s["progress"]["target"]) for s in tracked)
    want = sum(s["progress"]["target"] for s in tracked)
    committed = [preorder_cost(v) for v in pre]
    iso = today.isoformat()
    total = _bucket([v for _, v in owned])
    return {
        "currency": currency,
        "spent": total["spent"],
        "average": total["average"],
        "owned_count": len(owned_all),
        "unpriced_count": sum(v["price_paid"] is None for _, v in owned_all),
        "undated_spend": undated,
        "preorders": {"count": len(pre_all), "committed": sum(c or 0 for c in committed),
                      "unpriced": sum(preorder_cost(v) is None for v in pre_all)},
        "other_currencies": sorted(others.values(), key=lambda o: o["currency"]),
        "by_format": {f: _bucket([v for _, v in owned if v["format"] == f]) for f in ("physical", "digital")},
        "by_media": {m: _bucket([v for s, v in owned if s["media_type"] == m]) for m in MEDIA},
        "by_series": sorted(
            ({"id": s["id"], "title": s["title"], "media_type": s["media_type"],
              **_bucket([v for v in s["volumes"] if v["status"] == "owned" and v["currency"] == currency])}
             for s in library), key=lambda r: (-r["spent"], r["title"].lower())),
        "months": [{"month": k, **months[k]} for k in sorted(months)],
        "completion": {"owned": have, "target": want, "percent": have * 100 // want if want else 0,
                       "series_complete": sum(s["progress"]["owned"] >= s["progress"]["target"] for s in tracked),
                       "series_count": len(tracked)},
        "gap_count": sum(len(s["gaps"]) for s in library if s["status"] != "dropped"),
        "upcoming_count": sum(1 for s, v in rows if (v["release_date"] or "") >= iso and _follows(s, v)
                              and v["number"] not in s["hidden"]),
    }


def upcoming(library: list[dict], stores: list[dict], where: dict, today: date) -> dict:
    """arrived: pre-orders already released. dated: future releases. next: next volume to get, no future date.
    recent: other releases of the last 90 days, including ones you own.

    hidden: any of those the user hid. finished: next volumes of series that are complete, for the series page only.
    """
    arrived, dated, nxt, hidden, finished, recent = [], [], [], [], [], []
    iso, since = today.isoformat(), (today - timedelta(days=RECENT)).isoformat()
    for s in library:
        # Audio volumes already have their exact fallback. The card may show another recording.
        default_cover = None if s["media_type"] == "audiobook" else s["cover"]
        head = {"series_id": s["id"], "series_title": s["title"], "media_type": s["media_type"], "cover": s.get("next_cover", s["cover"]),
                "single": s["single"]}
        listed = set()
        held = {v["number_milli"] for v in s["volumes"] if v["status"] == "owned" and not v.get("side_story")}
        for v in s["volumes"]:
            if (v["status"] != "preorder" and since <= (v["release_date"] or "") < iso
                    and s["status"] != "dropped" and (s["status"] != "completed" or s["single"])):
                off = v["number"] in s["hidden"]
                (hidden if off else recent).append({
                    **head, **v, "volume_id": v["id"], "cover": v["cover"] or default_cover, "recorded": True,
                    "days": (date.fromisoformat(v["release_date"]) - today).days})
                if off:
                    listed.add(v["number_milli"])  # hidden once is enough
            if not _follows(s, v):
                continue
            put = hidden.append if v["number"] in s["hidden"] else None
            row = {**head, **v, "volume_id": v["id"], "cover": v["cover"] or default_cover, "recorded": True}
            if v["release_date"] and v["release_date"] >= iso:
                row["days"] = (date.fromisoformat(v["release_date"]) - today).days
                (put or dated.append)(row)
            elif v["status"] == "preorder" and v["release_date"]:
                (put or arrived.append)(row)
            elif v["status"] == "preorder" or (
                s["media_type"] == "audiobook" and v["status"] == "wishlist" and not v["release_date"]
            ):
                (put or nxt.append)(row)
            else:
                continue
            listed.add(v["number_milli"])
        if s["status"] == "dropped" or not held:
            continue
        n = s["progress"]["next_number_milli"]
        past_end = n // 1000 > (s["total_volumes"] or 0) and s["total_volumes"] is not None
        if n in listed or str(n) in s["progress"].get("split", {}) or (past_end and s["status"] != "ongoing"):
            continue
        rec = next((v for v in s["volumes"] if v["number_milli"] == n), None)
        # Nothing more is coming, or you already have all of it.
        done = past_end or (s["status"] == "completed" and not s["single"])
        put = finished if done else hidden if domain.format_number(n) in s["hidden"] else nxt
        if rec:
            put.append({**head, **rec, "volume_id": rec["id"], "cover": rec["cover"] or default_cover, "recorded": True})
        else:
            put.append({**head, **virtual_volume(s, n, stores, where), "recorded": False, "status": None,
                        "release_date": None, "price_paid": None, "rrp": None, "format": "digital" if s["media_type"] == "audiobook" else "physical",
                        "currency": None, "unannounced": past_end})
    dated.sort(key=lambda r: (r["release_date"], r["series_title"].lower(), r["number_milli"]))
    arrived.sort(key=lambda r: r["release_date"], reverse=True)
    recent.sort(key=lambda r: r["release_date"], reverse=True)
    hidden.sort(key=lambda r: (r["series_title"].lower(), r["number_milli"]))
    nxt.sort(key=lambda r: (r["series_title"].lower(), r["number_milli"]))
    return {"today": iso, "horizon": {d: (today + timedelta(days=d)).isoformat() for d in (30, 90)},
            "arrived": arrived, "recent": recent, "dated": dated, "next": nxt, "hidden": hidden, "finished": finished}
