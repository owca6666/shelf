"""Turn separate books into a series, and take a book back out again."""
import secrets

from . import domain, repo


def _books(con, items: list) -> list[tuple[dict, list[dict], int]]:
    """-> [(book, its editions, new number)]. Each item must be one book, not a series."""
    out, seen, numbers = [], set(), {}
    for item in items:
        sid = item.get("series_id") if isinstance(item, dict) else None
        row = con.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
        if not row or sid in seen:
            raise repo.NotFound("One of those books is no longer in your library")
        seen.add(sid)
        volumes = [dict(v) for v in con.execute("SELECT * FROM volumes WHERE series_id=?", (sid,))]
        if len({v["number_milli"] for v in volumes}) != 1:
            raise ValueError(f"'{row['title']}' is already a series")
        number = domain.parse_number(item.get("number") or "")
        if number in numbers:
            raise ValueError(f"'{numbers[number]}' and '{row['title']}' are both number {domain.format_number(number)}")
        numbers[number] = row["title"]
        out.append((dict(row), volumes, number))
    if not out:
        raise ValueError("Choose at least one book")
    return out


def group(con, data: dict) -> int:
    """data: {items: [{series_id, number}], target_id or title + media_type + status}. Returns the series id."""
    items = data.get("items")
    if not isinstance(items, list) or len(items) > 500:
        raise ValueError("Choose at least one book")
    books = _books(con, items)
    target, title = data.get("target_id"), str(data.get("title") or "").strip()

    if target is None:
        if not title:
            raise ValueError("Give the series a name")

        def shared(field):
            values = {b[field] for b, _, _ in books}
            return values.pop() if len(values) == 1 else ""
        fields = {"title": title, "media_type": data.get("media_type") or books[0][0]["media_type"],
                  "status": data.get("status") or "ongoing", "author": shared("author"), "publisher": shared("publisher"),
                  "auto_update": any(b["auto_update"] for b, _, _ in books)}
        # A series may share its name with one of its books, which still exists at this point.
        target = repo.save_series(con, {**fields, "title": secrets.token_hex(16)})
    else:
        fields = {}
        if target in {b["id"] for b, _, _ in books} or not con.execute("SELECT 1 FROM series WHERE id=?", (target,)).fetchone():
            raise repo.NotFound("That series no longer exists")

    for book, volumes, number in books:
        for v in volumes:
            taken = repo.find_volume(con, target, number, v["format"])
            if taken:
                raise repo.Conflict(f"The series already has a number {domain.format_number(number)}. "
                                    f"Choose another number for '{book['title']}'")
            con.execute(f"UPDATE volumes SET series_id=?, number_milli=?, title=?, cover_file=?, {repo.TOUCH} WHERE id=?",
                        (target, number, v["title"] or book["title"], v["cover_file"] or book["cover_file"], v["id"]))
            if book["notes"] and not v["notes"]:
                con.execute("UPDATE volumes SET notes=? WHERE id=?", (book["notes"], v["id"]))
        repo.delete(con, "series", book["id"])

    row = con.execute("SELECT status, total_volumes FROM series WHERE id=?", (target,)).fetchone()
    highest = max((r[0] for r in con.execute("SELECT number_milli FROM volumes WHERE series_id=?", (target,)))) // 1000
    if row["total_volumes"] is not None or (row["status"] == "completed" and highest > 1):
        fields["total_volumes"] = max(row["total_volumes"] or 0, highest, 1)
    repo.save_series(con, fields, target)
    return target


def take_out(con, volume_id: int) -> int:
    """Make one volume a book of its own. Returns the new book's id."""
    v = con.execute("SELECT * FROM volumes WHERE id=?", (volume_id,)).fetchone()
    if not v:
        raise repo.NotFound("That volume no longer exists")
    s = con.execute("SELECT * FROM series WHERE id=?", (v["series_id"],)).fetchone()
    if repo.is_single(s):
        raise ValueError("This book is not part of a series")
    left = con.execute("SELECT count(*) FROM volumes WHERE series_id=? AND id!=?", (s["id"], volume_id)).fetchone()[0]
    title = v["title"] or f"{s['title']} {domain.format_number(v['number_milli'])}"
    book = {"title": secrets.token_hex(16), "media_type": s["media_type"], "status": "completed", "total_volumes": 1,
            "author": s["author"], "publisher": s["publisher"], "auto_update": s["auto_update"]}
    sid = repo.save_series(con, book)
    con.execute(f"UPDATE volumes SET series_id=?, number_milli=1000, side_story=0, title='', {repo.TOUCH} WHERE id=?", (sid, volume_id))
    if not left:
        repo.delete(con, "series", s["id"])
    repo.save_series(con, {"title": title}, sid)
    return sid
