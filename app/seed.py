"""Optional sample library. ISBNs and release dates are real; prices paid and purchase dates are made up."""
from datetime import date, timedelta

from . import links, repo

COTE = "Classroom of the Elite"


def _ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def load(con) -> None:
    # number, isbn13, release date, status, paid (pence), bought days ago
    data = [
        (dict(title=COTE, media_type="light_novel", status="completed", publisher="Seven Seas",
              author="Syougo Kinugasa", demographic="Year 1", total_volumes=11,
              notes="Sample series. Volumes 4.5, 7.5 and 11.5 are side stories and do not count toward the 11."), [
            ("1", "9781642751376", "2019-05-07", "owned", 999, 330),
            ("2", "9781642751390", "2019-08-13", "owned", 999, 330),
            ("3", "9781642757231", "2019-11-19", "owned", 1099, 290),
            ("4", "9781645051978", "2020-02-25", "owned", 1099, 255),
            ("4.5", "9781645054375", "2020-06-16", "owned", 1050, 255),
            ("5", "9781645054863", "2020-07-21", "owned", 1099, 190),
            ("6", "9781645057512", "2020-10-13", "wishlist", None, None),
        ]),
        (dict(title=f"{COTE}: Year 3", media_type="light_novel", status="ongoing", publisher="Seven Seas",
              author="Syougo Kinugasa", demographic="Year 3", notes="Sample series."), [
            ("1", "9798895619339", "2026-05-05", "owned", 1199, 120),
            ("2", "9798897659005", "2026-09-01", "owned", 1199, 60),
            ("3", "9798898631734", "2026-12-29", "preorder", 1149, None),
            ("4", "9798898639112", "2027-03-23", "wishlist", None, None),
        ]),
        (dict(title="Frieren: Beyond Journey's End", media_type="manga", status="ongoing", publisher="VIZ Media",
              author="Kanehito Yamada, Tsukasa Abe", demographic="Shonen", total_volumes=14,
              notes="Sample series. Volume 7 is missing on purpose."), [
            ("1", "9781974725762", "2021-11-09", "owned", 899, 310),
            ("2", "9781974727230", "2022-01-11", "owned", 899, 310),
            ("3", "9781974727247", "2022-03-08", "owned", 749, 225),
            ("4", "9781974727254", "2022-05-17", "owned", 749, 225),
            ("5", "9781974730070", "2022-07-19", "owned", 899, 160),
            ("6", "9781974734009", "2022-10-18", "owned", 899, 95),
            ("7", "9781974736201", "2023-01-17", "missing", None, None),
            ("8", "9781974738601", "2023-06-20", "owned", 899, 95),
            ("9", "9781974740604", "2023-10-17", "owned", 799, 30),
            ("10", "9781974743612", "2024-02-20", "owned", 799, 30),
        ]),
    ]
    settings = repo.get_settings(con)
    region, currency = settings["region"], settings["currency"]
    shop = links.REGIONS[region]["stores"][0][1]
    if region == "PL":
        data[2] = (dict(title="Frieren. U kresu drogi", media_type="manga", status="ongoing", publisher="Studio JG",
                        author="Kanehito Yamada, Tsukasa Abe", demographic="Shonen",
                        notes="Sample series, Polish edition. Volume 7 is missing on purpose."), [
            ("1", "9788382571257", "2023-04-24", "owned", 2999, 310),
            ("2", "9788382572148", None, "owned", 2999, 310),
            ("3", "9788382572582", None, "owned", 2999, 225),
            ("4", "9788382573213", "2023-11-14", "owned", 3299, 225),
            ("5", "9788382573718", "2024-01-22", "owned", 3049, 160),
            ("6", "9788382573954", "2024-03-18", "owned", 3049, 95),
            ("7", "9788382574463", "2024-06-17", "missing", None, None),
            ("8", "9788382575149", "2024-08-12", "owned", 3049, 95),
            ("9", "9788382575675", "2024-10-21", "owned", 3499, 30),
            ("10", "9788382576207", "2025-01-13", "owned", 3499, 30),
        ])
        for _, volumes in data[:2]:  # English imports, at invented zloty prices
            volumes[:] = [(n, i, r, s, p and p * 5 // 100 * 100 + 99, d) for n, i, r, s, p, d in volumes]
    rrp = {"PL": (3499, 5999)}.get(region, (899, 1199))
    for series, volumes in data:
        try:
            sid = repo.save_series(con, series, is_sample=True)
        except repo.Conflict:  # you already track this one
            continue
        for number, isbn, released, status, paid, days in volumes:
            repo.save_volume(con, dict(
                series_id=sid, number=number, isbn13=isbn, release_date=released, status=status, price_paid=paid,
                rrp=rrp[series["media_type"] != "manga"], currency=currency,
                purchase_date=_ago(days) if days else None, purchased_from=shop if days else ""))


def remove(con) -> int:
    return con.execute("DELETE FROM series WHERE is_sample=1").rowcount
