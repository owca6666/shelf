from datetime import date, timedelta

import pytest

from app import db, jobs, repo


def test_purchase_series(env):
    db.migrate()
    with db.write() as con:
        repo.init_defaults(con)
        for media in ("audiobook", "other"):
            con.execute("INSERT INTO series(title,media_type,status) VALUES ('Stars',?,'ongoing')", (media,))
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        con.executemany("INSERT INTO volumes(series_id,number_milli,status,release_date,price_paid,purchase_date,format,currency) "
                        "VALUES(?,?,?,?,?,?,'digital','GBP')", [
                            (1, 1000, "owned", None, 599, "2024-01-01"),
                            (1, 2000, "wishlist", date.today().isoformat(), None, None),
                            (1, 2500, "missing", None, None, None),
                            (1, 3000, "preorder", None, 899, "2025-03-01"),
                            (1, 4000, "wishlist", tomorrow, None, None),
                            (2, 1000, "wishlist", None, None, None),
                        ])
        with pytest.raises(repo.Conflict):
            repo.purchase_series(con, 1, {"volume_ids": [2, 3, 6]})
        with pytest.raises(ValueError):
            repo.purchase_series(con, 1, {"volume_ids": [2, 3], "include_upcoming": "false"})
        assert repo.purchase_series(con, 1, {"volume_ids": [2, 3]}) == 2
        rows = con.execute("SELECT status,price_paid,purchase_date FROM volumes ORDER BY id").fetchall()
        assert [r[0] for r in rows] == ["owned", "owned", "owned", "preorder", "wishlist", "wishlist"]
        assert tuple(rows[0]) == ("owned", 599, "2024-01-01")
        assert tuple(rows[1]) == ("owned", None, None)
        assert repo.purchase_series(con, 1, {"volume_ids": [4, 5], "include_upcoming": True}) == 2
        assert tuple(con.execute("SELECT status,price_paid,purchase_date FROM volumes WHERE id=4").fetchone()) == (
            "owned", 899, "2025-03-01")
        assert repo.get_series(con, 1)["progress"]["owned"] == 4
        assert repo.get_series(con, 2)["progress"]["owned"] == 0


def test_refresh_all_tracked(env):
    db.migrate()
    with db.write() as con:
        repo.init_defaults(con)
        con.executemany("INSERT INTO series(title,media_type,status,auto_update,source) VALUES (?,?,?,?,?)", [
            ("A", "audiobook", "ongoing", 1, '{"provider":"audiosilo","slug":"a"}'),
            ("B", "audiobook", "ongoing", 1, '{"provider":"audiosilo","slug":"b"}'),
            ("C", "audiobook", "ongoing", 0, '{"provider":"audiosilo","slug":"c"}'),
            ("D", "audiobook", "dropped", 1, '{"provider":"audiosilo","slug":"d"}'),
            ("E", "audiobook", "ongoing", 1, None),
            ("F", "manga", "ongoing", 1, '{"provider":"wikipedia"}'),
        ])
    checked, covered = [], []

    def sync(sid, title, media, source):
        checked.append(sid)
        if sid == 1:
            raise jobs.providers.Unavailable("offline")
        return {"status": "applied", "report": {"added": 3, "dates": 1}}

    env.setattr(jobs, "sync_series", sync)
    env.setattr(jobs, "_covers", lambda sid, followed: covered.append((sid, followed)))
    assert jobs.start_audio_refresh()
    assert not jobs.start_audio_refresh()
    jobs.refresh_audio()
    assert checked == [1, 2] and covered == [(2, True)]
    assert not jobs.audio_progress["running"] and not jobs.state["running"]
    assert jobs.audio_progress["done"] == jobs.audio_progress["total"] == 2
    assert "Failed (1): A" in jobs.audio_progress["message"]
    assert "3 new recordings" in jobs.audio_progress["message"]
