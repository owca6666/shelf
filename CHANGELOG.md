# Changelog

The section for each version becomes the notes of its release.

## 1.15.2

- The dashboard counts books and audiobooks separately. Each has its own row: spent, owned, series completion and upcoming releases.
- Gaps to fill and the spending breakdown no longer mix the two either.

## 1.15.1

- **Recently released** has a **Hide owned** button that leaves out the books and audiobooks you already own. Shelf remembers your choice in that browser.
- You can also hide a single volume you own. **Show hidden** brings it back.

## 1.15.0

- **Next to get** has its own page in the left menu, with a filter for books or audiobooks. On a phone, open it from Upcoming.
- Upcoming and Audiobooks have a new section, **Recently released**: what came out in the last 90 days, newest first, including volumes you own.
- Pre-orders and tracked audiobooks without a date stay in Upcoming, under **Awaiting a release date**.
- Correcting a book's ISBN no longer stops Shelf from updating its release date. Dates you typed are still never changed. If you corrected an ISBN in 1.14.0, clear the release date to let Shelf fill it in again.
- If a volume list comes from Google Books and your key is missing, the update now says so, instead of saying the list has moved.

## 1.14.0

- Track audiobook releases by series, choose a narrator and see upcoming recordings. Search AudioSilo Meta by title or paste an Audible series link. Refresh one series or all active audiobook series.
- Open the matching Audible UK recording when available, or search by title. Shelf downloads available covers and can reuse artwork from matching books and light novels.
- The redesigned Library groups matching editions under one title. Each edition keeps its own purchases, spending and release dates. Turn off **Group editions** to see them separately.
- Mark a series bought after reviewing the volumes. Future releases and pre-orders are optional.
- Split audiobooks such as 3.1 and 3.2 count together for progress. Mark side stories manually in the volume editor, or when adding multiple volumes.
- Windows and Docker share the same updates. Make a full backup before upgrading. Shelf upgrades the library automatically on first start.

## 1.13.2

- Special editions, such as "Grimoire Edition", "Deluxe" or "Omnibus", are no longer filled in automatically from the ordinary edition's volume list. **Find volumes** still offers that list, so you can choose it yourself.
- Series that already use a list keep it. If one has the wrong edition's volumes, unlink the list on its page and delete them.

## 1.13.1

- Shelf now stays under Wikipedia's limit of 10 requests a minute, which could stop English volume lists from updating. With many series, an update takes a few minutes, and **Find volumes** may wait up to a minute if you use it many times in a row.
- A light novel's illustrator is no longer filled in as its author. Authors already saved stay as they are; correct them with **Edit**.

## 1.13.0

- Finds more Polish volumes: books the National Library of Poland doesn't list yet, including announced ones if the publisher has registered them. Shelf uses the ISBNs in a series to find its publisher, then looks for the series in that publisher's list from e-ISBN, Poland's ISBN registry.
- The first search for a publisher can take up to a minute. The list is then saved, and Shelf asks only for changes, at most once a day.
- Some publishers register books only when they come out, so their announced books still have to be added by hand. Very large publishers are left out.

## 1.12.1

- Exact release dates for Polish books work again. e-ISBN, Poland's ISBN registry, no longer lets programs search it by title, so Shelf now takes the volumes from the National Library of Poland and asks e-ISBN about each ISBN.
- Announced Polish books are no longer found before the National Library of Poland lists them. You can still add one yourself, with its date.
- e-ISBN is asked more slowly, a few books at a time, so **Find volumes** and **Update all series** can take longer.
- Fixed a problem on some computers where Shelf could not connect to a site because Windows had not stored its security certificate yet.

## 1.12.0

- Leave a series out of automatic updates: open it, choose **Edit** and untick **Update automatically**. Shelf then stops looking for its new volumes, dates and covers, both daily and with **Update all series**. The buttons on the series page still work.
- **Settings** lists the series you left out.

## 1.11.0

First public release.

- Series, volumes and missing volumes, spending, and upcoming releases you can hide
- Search for any book by author, title or ISBN, in Polish or English editions
- Volumes, ISBNs, release dates and covers found for you
- Prices from Polish or UK bookshops, only when you ask
- Windows 11 app and Docker image
