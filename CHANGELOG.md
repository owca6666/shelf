# Changelog

The section for each version becomes the notes of its release.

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
