"""Headings and first ISBNs copied from the live Wikipedia pages on 24 December 2026.

Format: heading lines as they are; '#' starts a volume list whose first volume has that ISBN.
"""
import pytest

from app import discover, wiki

OUTLINES = {
    "Solo Leveling": """== Media ==
=== Web novel ===
==== Volumes ====
==== Second edition====
#978-1-9753-1927-4
=== Webtoon ===
==== Volumes ====
#978-1-9753-1943-4
=== ''Solo Leveling: Ragnarok'' ===""",
    "List of That Time I Got Reincarnated as a Slime volumes": """==Light novels==
#978-0-316-41420-3
==Manga==
===''That Time I Got Reincarnated as a Slime''===
#978-1-63236-506-4
===''That Time I Got Reincarnated as a Slime: The Ways of the Monster Nation''===
#978-1-9753-1350-0
===''The Slime Diaries: That Time I Got Reincarnated as a Slime''===
#978-1-64212-968-7
===''That Time I Got Reincarnated as a Slime: Trinity in Tempest''===
#978-1-64651-176-1
===''That Time I Got Reincarnated (Again!) as a Workaholic Slime''===
#978-1-64659-554-9""",
    "Spy Classroom": """== Media ==
=== Light novels ===
==== Volumes ====
===== Main series =====
#978-1-9753-2240-3
===== Short stories =====
#978-1-9753-6496-0
=== Manga ===
==== Volumes ====
===== First part =====
#978-1-9753-3888-6
===== Second part =====
#979-8-8554-0292-6""",
    "List of Goblin Slayer volumes": """==Light novels==
===''Goblin Slayer''===
#978-0-316-50159-0
===Side stories===
====''Goblin Slayer Side Story: Year One''====
#978-1-9753-0284-9
==Manga==
===''Goblin Slayer''===
#978-0-316-43972-5
===''Goblin Slayer Side Story: Year One''===
#978-1-9753-2928-0
===''Goblin Slayer: Brand New Day''===
#978-1-9753-5762-7""",
    "List of The Apothecary Diaries volumes": """==Light novel==
#978-1-7183-6118-8
==Manga==
===''The Apothecary Diaries''===
#978-1-64609-070-9
=== ''Maomao's Notes on the Inner Palace'' ===
#978-1-9747-6871-4""",
    "List of Attack on Titan chapters": """== Manga ==
=== ''Attack on Titan'' ===
#978-1-61262-024-4
=== ''Before the Fall'' ===
#978-1-61262-910-0
== Novels ==
=== ''Before the Fall'' ===
#978-1-939130-86-0""",
    "List of Sword Art Online light novels": """==Volume list==
===''Sword Art Online''===
#978-0-316-37124-7
===''Sword Art Online: Progressive''===
#978-0-316-25936-1""",
    "List of Sword Art Online manga volumes": """== Volumes ==
=== ''Sword Art Online: Aincrad'' ===
#978-0-316-37123-0
=== ''Sword Art Online: Progressive'' ===
#978-0-316-25937-8""",
    "List of Mushoku Tensei volumes": """== Web novel ==
== Light novel ==
#978-1-64275-138-3
=== ''Redundant Reincarnation'' ===
#979-8-89160-510-7
== Manga ==
=== Volumes ===
#978-1-62692-235-8""",
    "List of Re:Zero volumes": """== Light novels ==
=== Volumes ===
#978-0-316-31530-2
=== Short story collections ===
#978-1-9753-9251-2
== Manga ==
=== Main arcs ===
==== ''A Day in the Capital'' ====
#978-0-316-31531-9""",
    "Witch Hat Atelier Kitchen": "==Publication==\n===Volumes===\n#978-1-64-651843-2",
    "List of Witch Hat Atelier chapters": "== Volumes ==\n#978-1-63236-770-9",
    "List of Oshi no Ko chapters": "== Volumes ==\n#978-1-9753-6317-8",
}


def text(outline):
    return "\n".join(
        "{{Graphic novel list/header\n| Language = Japanese\n}}\n{{Graphic novel list\n | VolumeNumber    = 1\n"
        f" | LicensedRelDate = May 21, 2019\n | LicensedISBN    = {ln[1:]}\n}}}}\n{{{{Graphic novel list/footer}}}}"
        if ln[0] == "#" else ln for ln in outline.split("\n"))


@pytest.mark.parametrize("title,media,isbn", [
    ("Solo Leveling", "light_novel", "978-1-9753-1927-4"),
    ("Solo Leveling", "manga", "978-1-9753-1943-4"),
    ("That Time I Got Reincarnated as a Slime", "light_novel", "978-0-316-41420-3"),
    ("That Time I Got Reincarnated as a Slime", "manga", "978-1-63236-506-4"),
    ("That Time I Got Reincarnated as a Slime: Trinity in Tempest", "manga", "978-1-64651-176-1"),
    ("Spy Classroom", "light_novel", "978-1-9753-2240-3"),
    ("Spy Classroom", "manga", None),                                       # four parts: ask
    ("Goblin Slayer", "light_novel", "978-0-316-50159-0"),
    ("Goblin Slayer Side Story: Year One", "manga", "978-1-9753-2928-0"),
    ("The Apothecary Diaries", "light_novel", "978-1-7183-6118-8"),
    ("The Apothecary Diaries", "manga", "978-1-64609-070-9"),
    ("Attack on Titan", "manga", "978-1-61262-024-4"),
    ("Attack on Titan: Before the Fall", "manga", "978-1-61262-910-0"),
    ("Attack on Titan: Before the Fall", "light_novel", "978-1-939130-86-0"),
    ("Sword Art Online", "light_novel", "978-0-316-37124-7"),
    ("Sword Art Online", "manga", None),                                    # many arcs: ask
    ("Sword Art Online: Progressive", "manga", "978-0-316-25937-8"),
    ("Sword Art Online Progressive", "light_novel", "978-0-316-25936-1"),
    ("Mushoku Tensei: Jobless Reincarnation", "light_novel", "978-1-64275-138-3"),
    ("Mushoku Tensei: Jobless Reincarnation", "manga", "978-1-62692-235-8"),
    ("Re:ZERO -Starting Life in Another World-", "light_novel", "978-0-316-31530-2"),
    ("Re:ZERO -Starting Life in Another World-", "manga", None),
    ("Witch Hat Atelier", "manga", "978-1-63236-770-9"),
    ("Witch Hat Atelier Kitchen", "manga", "978-1-64-651843-2"),
    ("Oshi no Ko", "manga", "978-1-9753-6317-8"),
    ("Witch Hat Atelier: Grimoire Edition", "manga", None),  # its own ISBNs: the ordinary list is only offered
    ("Witch Hat Atelier: Deluxe", "manga", None),
    ("Witch Hat Atelier (3-in-1)", "manga", None),
    ("Witch Hat Atelier: Collector’s Box Set", "manga", None),
    ("Witch Hat Atelier: A Tale of Magic", "manga", "978-1-63236-770-9"),  # an ordinary subtitle still matches
])
def test_real_layouts(env, title, media, isbn):
    wiki_ = discover.WIKIPEDIA
    env.setattr(wiki_, "search", lambda t: [p for p in OUTLINES if discover._related(t, p)])
    env.setattr(wiki_, "pages", lambda names: {p: text(OUTLINES[p]) for p in names})
    found, problems = discover.find(title, media)
    assert not problems and found
    picked = found[0]["volumes"][1000]["isbn13"] if found[0].get("best") else None
    assert picked == (isbn and isbn.replace("-", ""))
