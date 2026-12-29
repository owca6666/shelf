from datetime import date

from app import db, repo, stats


def test_editions(env):
    db.migrate()
    with db.write() as con:
        repo.init_defaults(con)
        con.executemany("INSERT INTO series(title,media_type,status,author,cover_file) VALUES(?,?,'ongoing',?,?)", [
            ("Stars (Light Novel)", "light_novel", "Ann Lee", "stars.jpg"),
            ("STARS - Audiobook", "audiobook", "Lee, Ann", None),
            ("Stars", "manga", "Ann Lee", "comic.jpg"),
            ("Stars", "other", "Someone Else", "wrong.jpg"),
            ("Stars Year 2", "audiobook", "Ann Lee", None),
            ("Stars", "audiobook", "", None),
        ])
        con.executemany("INSERT INTO volumes(series_id,number_milli,format,status,currency,cover_file) "
                        "VALUES(?,?,?,'owned','PLN',?)", [
                            (1, 1000, "physical", "one.jpg"), (1, 1500, "physical", "extra.jpg"),
                            (1, 4000, "physical", "four.jpg"), (2, 1000, "digital", "own.jpg"),
                            (2, 1500, "digital", None), (2, 3500, "digital", None),
                            (3, 3500, "physical", "comic.jpg"),
                        ])
        library = repo.library(con)
        rows = {s["id"]: s for s in library}
        audio = rows[2]
        assert audio == repo.get_series(con, 2)
        assert rows[1]["edition_group"] == audio["edition_group"] == rows[3]["edition_group"]
        assert rows[4]["edition_group"] != audio["edition_group"] != rows[5]["edition_group"]
        assert "edition_group" not in rows[6] and not rows[6]["cover"]
        assert [v["cover"] for v in audio["volumes"]] == [
            "/api/covers/own.jpg", "/api/covers/extra.jpg", "/api/covers/stars.jpg"]
        assert repo.get_volume(con, 5)["cover_fallback"]
        upcoming = stats.upcoming(library, [], repo.link_context(con), date.today())
        assert next(r for r in upcoming["next"] if r["series_id"] == 2)["cover"] == "/api/covers/four.jpg"
        assert con.execute("SELECT cover_file FROM volumes WHERE id=5").fetchone()[0] is None
        con.execute("UPDATE volumes SET cover_file='recording.jpg' WHERE id=5")
        assert repo.get_volume(con, 5)["cover"] == "/api/covers/recording.jpg"
        con.execute("DELETE FROM series WHERE id=4")
        assert repo.get_series(con, 6)["edition_group"] == audio["edition_group"]
        con.execute("DELETE FROM series WHERE id=1")
        assert not repo.get_volume(con, 6)["cover"]


def test_faraway_paladin(env):
    db.migrate()
    with db.write() as con:
        repo.init_defaults(con)
        con.execute("INSERT INTO series(title,media_type,status) VALUES ('The Faraway Paladin','audiobook','ongoing')")
        numbers = [1000, 2000, 3100, 3200, 4000]
        con.executemany("INSERT INTO volumes(series_id,number_milli,format,status,currency,price_paid) "
                        "VALUES(1,?,'digital','owned','GBP',599)", [(n,) for n in numbers])
        s = repo.get_series(con, 1)
        assert not s["gaps"] and s["progress"]["percent"] == 100
        assert s["progress"]["split"] == {"3000": "owned"}
        assert [v["number_milli"] for v in s["volumes"]] == numbers
        assert s["money"][0]["spent"] == 2995
        next_titles = stats.upcoming([s], [], repo.link_context(con), date.today())["next"]
        assert [x["number"] for x in next_titles] == ["5"]
        con.execute("DELETE FROM volumes WHERE number_milli=4000")
        con.execute("UPDATE volumes SET status='wishlist' WHERE number_milli>2000")
        s = repo.library(con)[0]
        next_titles = stats.upcoming([s], [], repo.link_context(con), date.today())["next"]
        assert [x["number"] for x in next_titles] == ["3.1", "3.2"]
