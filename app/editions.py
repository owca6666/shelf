"""Display groups and borrowed artwork. Never write either back to the library."""
import re
from collections import defaultdict

from .wiki import fold


_FORMAT = re.compile(r"\s*(?:[\[(]\s*|[-:\u2013\u2014]\s*|\s+)(?:audio\s*books?(?: series)?|light novels?|ln|manga|ebook|paperback|hardcover)\s*[\])]?\s*$", re.I)


class Editions:
    def __init__(self, rows, volumes):
        names = {}
        authors = defaultdict(set)
        for s in rows:
            title = _FORMAT.sub("", s["title"]).strip() or s["title"]
            key = fold(title) or title.casefold()
            author = " ".join(sorted(fold(s["author"] or "").split()))
            names[s["id"]] = (title, key, author)
            if author:
                authors[key].add(author)

        self.groups = {}
        self.covers = {}
        books = {}
        for s in rows:
            title, key, author = names[s["id"]]
            if not author and len(authors[key]) == 1:
                author = next(iter(authors[key]))
            if not author and len(authors[key]) > 1:
                continue
            group = key + "|" + author
            self.groups[s["id"]] = (group, title)
            if s["media_type"] in ("other", "light_novel"):
                books[s["id"]] = group
                if s["cover_file"]:
                    self.covers.setdefault((group, None), s["cover_file"])
        for v in volumes:
            if v["series_id"] in books and v["cover_file"]:
                self.covers.setdefault((books[v["series_id"]], v["number_milli"]), v["cover_file"])

    @classmethod
    def load(cls, con):
        return cls(con.execute("SELECT id,title,author,media_type,cover_file FROM series ORDER BY id").fetchall(),
                   con.execute("SELECT series_id,number_milli,cover_file FROM volumes WHERE cover_file IS NOT NULL "
                               "ORDER BY series_id,format DESC"))

    def fallback(self, sid, number, series_file):
        group = self.groups.get(sid, (None,))[0]
        return self.covers.get((group, number)) or series_file or self.covers.get((group, None))
