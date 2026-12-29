"""CSV and JSON import/export. Money travels as decimal text ("8.99")."""
import csv
import io
import json

from pydantic import ValidationError

from . import domain, repo
from .models import SeriesIn, VolumeIn

SERIES_COLS = ["series_title", "media_type", "series_status", "publisher", "author", "demographic",
               "total_volumes", "series_notes"]
VOLUME_COLS = ["volume_number", "volume_title", "format", "ownership", "isbn13", "isbn10", "asin", "release_date",
               "purchase_date", "price_paid", "rrp", "currency", "purchased_from", "store_urls", "volume_notes", "narrator", "side_story"]
SERIES_MAP = {"series_title": "title", "series_status": "status", "series_notes": "notes"}
VOLUME_MAP = {"volume_number": "number", "volume_title": "title", "ownership": "status", "volume_notes": "notes"}


class ImportProblem(Exception):
    def __init__(self, errors):
        super().__init__("The file has problems")
        self.errors = errors


# --- export ---------------------------------------------------------------
def _volume_export(v) -> dict:
    keep = ("number", "title", "format", "status", "isbn13", "isbn10", "asin", "release_date", "purchase_date",
            "currency", "purchased_from", "store_urls", "notes", "narrator", "side_story")
    return {**{k: v[k] for k in keep}, "price_paid": domain.money_text(v["price_paid"], v["currency"]) or None,
            "rrp": domain.money_text(v["rrp"], v["currency"]) or None}


def export_json(con) -> str:
    return json.dumps({
        "app": "shelf", "format": 1,
        "settings": repo.get_settings(con),
        "stores": [{k: v for k, v in s.items() if k not in ("id", "position")} for s in repo.get_stores(con)],
        "series": [{**{f: s[f] for f in SeriesIn.model_fields}, "hidden": s["hidden"],
                    "volumes": [_volume_export(v) for v in s["volumes"]]}
                   for s in repo.library(con)],
    }, ensure_ascii=False, indent=2)


def _safe(value) -> str:
    """Stop spreadsheet apps running a cell such as '=HYPERLINK(...)' as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r", "'") else text


def _unsafe(text: str) -> str:
    return text[1:] if text[:1] == "'" and text[1:2] in ("=", "+", "-", "@", "\t", "\r", "'") else text


def export_csv(con) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, SERIES_COLS + VOLUME_COLS, lineterminator="\r\n")
    w.writeheader()
    for s in repo.library(con):
        head = {c: s[SERIES_MAP.get(c, c)] for c in SERIES_COLS}
        for v in s["volumes"] or [None]:
            row = dict(head)
            if v:
                x = _volume_export(v)
                row |= {c: x[VOLUME_MAP.get(c, c)] for c in VOLUME_COLS}
                row["store_urls"] = json.dumps(v["store_urls"]) if v["store_urls"] else ""
            w.writerow({k: _safe(val) for k, val in row.items()})
    return "\ufeff" + buf.getvalue()  # BOM so Excel reads Japanese titles correctly


# --- import ---------------------------------------------------------------
def _slug(text) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_csv(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    reader.fieldnames = [_slug(f) for f in reader.fieldnames or []]
    if "series_title" not in reader.fieldnames:
        raise ImportProblem(["The CSV needs a series_title column. Export a CSV to see the full layout."])
    groups: dict[tuple, dict] = {}
    errors = []
    for line, raw in enumerate(reader, start=2):
        row = {k: _unsafe(v.strip()) for k, v in raw.items() if k and isinstance(v, str) and v.strip()}
        if not row:
            continue
        where = f"Row {line}"
        if "series_title" not in row:
            errors.append(f"{where}: series_title is empty")
            continue
        head = {SERIES_MAP.get(c, c): row[c] for c in SERIES_COLS if c in row}
        head["media_type"] = _slug(head.get("media_type", "manga"))
        if "status" in head:
            head["status"] = _slug(head["status"])
        g = groups.setdefault((head["title"].casefold(), head["media_type"]), {"where": where, "volumes": []})
        for k, v in head.items():
            g.setdefault(k, v)
        if "volume_number" in row:
            vol = {VOLUME_MAP.get(c, c): row[c] for c in VOLUME_COLS if c in row}
            for k in ("format", "status"):
                if k in vol:
                    vol[k] = _slug(vol[k])
            if "store_urls" in vol:
                try:
                    vol["store_urls"] = json.loads(vol["store_urls"])
                except ValueError:
                    errors.append(f"{where}: store_urls is not valid JSON")
                    continue
            g["volumes"].append({**vol, "where": where})
        elif any(c in row for c in VOLUME_COLS):
            errors.append(f"{where}: volume_number is empty")
    if errors:
        raise ImportProblem(errors)
    return list(groups.values())


def _parse_json(text: str) -> tuple[list[dict], dict]:
    try:
        doc = json.loads(text.lstrip("\ufeff"))
    except ValueError as e:
        raise ImportProblem([f"This is not valid JSON ({e})"]) from None
    if isinstance(doc, list):
        doc = {"series": doc}
    if not isinstance(doc, dict) or not isinstance(doc.get("series"), list):
        raise ImportProblem(["The JSON needs a 'series' list"])
    out = []
    for i, s in enumerate(doc["series"], 1):
        if not isinstance(s, dict) or not all(isinstance(v, dict) for v in s.get("volumes") or []):
            raise ImportProblem([f"Series {i} is not in the expected layout"])
        name = s.get("title") or f"Series {i}"
        out.append({**s, "where": str(name), "volumes": [
            {**{k: x for k, x in v.items() if x is not None}, "where": f"{name} vol. {v.get('number', '?')}"}
            for v in s.get("volumes") or []]})
    return out, doc


def _messages(where: str, e: Exception) -> list[str]:
    if isinstance(e, ValidationError):
        return [f"{where}: {'.'.join(map(str, x['loc'])) or 'row'}: {x['msg'].removeprefix('Value error, ')}"
                for x in e.errors()]
    return [f"{where}: {e}"]


def run_import(con, filename: str, data: bytes, include_settings: bool) -> dict:
    """Merge a file into the library. The caller rolls back on ImportProblem or for a dry run.

    Series match on title + type, volumes on number + format. Values in the file win;
    blank cells never erase what is already stored.
    """
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    doc: dict = {}
    if filename.lower().endswith(".json") or text.lstrip()[:1] in ("{", "["):
        groups, doc = _parse_json(text)
    else:
        groups = _parse_csv(text)

    default_currency = repo.get_settings(con)["currency"]
    report = {"series_added": 0, "series_updated": 0, "volumes_added": 0, "volumes_updated": 0, "settings": False}
    errors: list[str] = []
    for g in groups:
        fields = {k: v for k, v in g.items() if k in SeriesIn.model_fields and v is not None}
        try:
            found = con.execute("SELECT id FROM series WHERE title=? COLLATE NOCASE AND media_type=?",
                                (str(fields.get("title", "")).strip(), fields.get("media_type", "manga"))).fetchone()
            sid = repo.save_series(con, fields, found["id"] if found else None)
            for number in g.get("hidden") or []:
                repo.hide_release(con, sid, number, True)
        except (ValueError, repo.Conflict) as e:
            errors += _messages(g["where"], e)
            continue
        report["series_updated" if found else "series_added"] += 1
        for v in g["volumes"]:
            try:
                milli = domain.parse_number(v.get("number", ""))
                old = repo.find_volume(con, sid, milli, v.get("format", "physical"))
                cur = str(v.get("currency") or (old["currency"] if old else default_currency)).upper()
                vol = {k: x for k, x in v.items() if k in VolumeIn.model_fields}
                vol |= {"number_milli": milli, "currency": cur, "series_id": sid}
                for k in ("price_paid", "rrp"):
                    if k in vol:
                        vol[k] = domain.parse_money(vol[k], cur)
                repo.save_volume(con, vol, old["id"] if old else None)
                report["volumes_updated" if old else "volumes_added"] += 1
            except (ValueError, repo.Conflict) as e:
                errors += _messages(v["where"], e)
    if include_settings and doc:
        try:
            if isinstance(doc.get("settings"), dict):
                repo.update_settings(con, doc["settings"])
                report["settings"] = True
            if isinstance(doc.get("stores"), list) and doc["stores"]:
                repo.replace_stores(con, doc["stores"])
                report["settings"] = True
        except (ValueError, AttributeError) as e:
            errors += _messages("Settings", e)
    if errors:
        raise ImportProblem(errors)
    return report
