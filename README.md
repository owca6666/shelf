# Shelf

Keep track of your books, audiobooks, manga and light novels: what you own, which volumes are missing, what is coming out, and what you have spent. Runs on your own Windows PC or home server, and your library stays there.

![The dashboard, with totals, missing volumes and upcoming releases](docs/dashboard.png)

- **Series and gaps.** Own volumes 1–6 and 8–10, and Shelf tells you 7 is missing. Side stories like 14.5 work too.
- **Fills itself in.** Finds volumes, ISBNs, release dates and covers for Polish and English editions.
- **Any book.** Search by author, title or ISBN, not only manga.
- **Prices when you ask.** Compares what a book costs now at Polish or UK bookshops.
- **Your data is yours.** One SQLite file, daily backups, and CSV and JSON export.

| | |
|---|---|
| ![A series page with a missing volume marked](docs/series.png) | ![Upcoming releases by month](docs/upcoming.png) |

The app is in English. It starts set up for Poland (shops, złoty, Polish editions). For the UK, change **Settings > Where you buy**.

## Install

Everything is on the [Releases page](../../releases/latest).

### Windows 11

The local Shelf-Windows-Setup.zip builds the interface during installation.
Extract it to a writable folder and run Install Shelf.cmd. Setup downloads
a temporary copy of Node.js and the web dependencies. It checks the Node.js
archive before use and removes the temporary build tools afterwards.
The regular Shelf-Windows.zip already includes the compiled interface.

1. Download **Shelf-Windows.zip**, right-click it and choose **Extract All**.
2. Open the extracted folder and run **Install Shelf**. If Windows says it protected your PC, choose **More info > Run anyway**; it says this because the app isn't signed.
3. Shelf opens in its own window. Next time, use the icon on your desktop.

It needs no administrator rights, and installs Python for you if it's missing. Closing the window stops Shelf. To update, run the new version's **Install Shelf**; your library is kept in `%LOCALAPPDATA%\Shelf\data`.

### Docker or Portainer

1. Download **docker-compose.yml** from the Releases page.
2. **Portainer:** go to **Stacks > Add stack**, name it `shelf`, choose **Web editor** and paste the file in. Under **Environment variables**, add `APP_PASSWORD` with a password of your choice. Click **Deploy the stack**.
   **Command line:** `APP_PASSWORD=choose-one docker compose up -d`
3. Open `http://your-server:8420`.

Images are built for `amd64` and `arm64` (such as a Raspberry Pi 4 or 5 with a 64-bit system).

**To update:** download a full backup from **Settings**, then open the stack's **Editor**, click **Update the stack** and turn on **Re-pull image**. On the command line: `docker compose pull && docker compose up -d`. Your library is in the `shelf_data` volume and survives this. Shelf also copies the database before changing it. Don't tick the option to remove volumes if you ever delete the stack.

<details><summary>Building the image yourself</summary>

- **From this repository:** `docker build -t shelf:latest .`, then `docker compose up -d`.
- **In Portainer without Git:** go to **Images > Build a new image**, name it `shelf:latest`, choose **Upload** and pick **shelf-portainer-build.tar.gz** from the Releases page. In the stack, set `SHELF_IMAGE` to `shelf:latest` and leave **Re-pull image** off.

</details>

### Moving between Windows and Docker

Export **JSON** in one and use **Import a file** in the other. Covers are fetched again.

## Environment variables

| Variable | Default | What it does |
|---|---|---|
| `APP_PASSWORD` | empty | Requires this password to sign in. Empty means no login. Changing it signs every device out. |
| `SHELF_PORT` | `8420` | Port on your server |
| `TZ` | `Europe/Warsaw` | Decides what counts as "today" |
| `PUID` / `PGID` | `1000` | Owner of the data files |
| `DEFAULT_REGION` | `PL` | `PL` or `GB`: shops, currency and which editions to look for. Used on first start only. Change it later in Settings. |
| `SEED_SAMPLE_DATA` | `false` | `true` adds three sample series on first start |
| `BACKUP_KEEP` | `7` | Daily database backups to keep |
| `GOOGLE_BOOKS_API_KEY` | empty | Optional. Finds more covers and books. You can also type it in Settings instead. |
| `SHELF_IMAGE` | the published image | Use another image, such as one you built |

Also supported by the app: `DEFAULT_CURRENCY` (the region's own), `SESSION_DAYS` (30), and `FORWARDED_ALLOW_IPS`, which should be your reverse proxy's address so that login limits apply per visitor. Add them to the `environment` block if you need them.

## Data, permissions and backups

Everything is in `/app/data`: `shelf.db`, `covers/`, `backups/` and `session.key`.

- **Using a folder instead of a volume:** in the compose file, replace `shelf_data:/app/data` with an absolute path such as `/srv/shelf:/app/data`. The container starts as root only to give that folder to `PUID:PGID`, then runs as that user. Run `id` on the server to find your numbers.
- **Keep it on a local disk.** SQLite is unreliable on NFS and SMB shares.
- **Restore a full backup:** stop the container, delete `shelf.db-wal` and `shelf.db-shm` if present, unzip the backup into the data folder, and start it again.
- **Going beyond your home network:** set `APP_PASSWORD` and use a reverse proxy with HTTPS.

## How it counts

- **Gap:** a whole volume below the highest one you own or have pre-ordered that you have neither bought nor ordered. Anything you mark as Missing is also a gap. Owning 1–6 and 8–10 flags 7.
- **Side stories:** 4.5 or 0 are tracked and priced, but don't count toward completion.
- **Completion:** uses the series' total volumes. If you left that blank, it uses the highest volume you have recorded and says "so far". Dropped series are left out of the overall figure.
- **Total spent:** price paid on owned volumes only. Pre-orders are shown separately. Volumes with no price are counted and flagged, never guessed from RRP.
- **Currencies:** never converted or added together. The headline covers your main currency.
- **Money:** stored as whole pence, so there are no rounding errors.

## Finding books

**Find books** searches by author, title or ISBN, for any kind of book, in Polish or English editions. Polish results come from the National Library of Poland, English ones from Open Library, and both from Google Books if you add a key.

## Automatic volumes, ISBNs and release dates

When you add a series, Shelf looks for its volume list and brings in every volume with its ISBN and release date. Ones you don't own go on your wishlist. For series you already have, use **Find volumes** on the series page, or **Settings > Update all series**.

- **With Poland chosen:** the National Library of Poland, and the publisher's list from the e-ISBN registry, which adds exact release dates and newer books. An announced book appears if its publisher has registered it; otherwise you can add it yourself. The first search for a publisher can take up to a minute. Very large publishers' lists are left out. English lists are offered for you to choose.
- **With the United Kingdom chosen:** Wikipedia's volume lists. Dates are often the US release, and UK shops can differ. Wikipedia limits how often Shelf may ask, so an update can take a few minutes.
- **When it isn't sure,** it shows the options and lets you choose.
- **Once a day** it checks manga, light novels and any list you linked. Turn this off in Settings, or for one series with **Edit > Update automatically**. That also leaves it out of **Update all series**, but not of the buttons on its own page.
- **Your entries win.** A date or ISBN you typed is never changed, and a volume you deleted is not added back by the daily check.

## Dashboard and navigation

The dashboard highlights your next dated release. Select **View details** to open its title, or scroll **Recently added** sideways to revisit your newest titles. Spending and gaps appear below. On desktop, **Audiobooks** opens audio releases directly. On phones, choose **Upcoming** and then **Audiobooks**. Expand **Shop links** on a book release to see the shops. Audiobooks show an Audible button.

## Library groups and covers

Open a volume, tick Mark as side story and save. It keeps its number,
price and release date, but no longer counts toward main series progress
or joins split audiobook parts. Clear the checkbox to restore automatic
numbering. You can also mark several new volumes at once. CSV and JSON
exports keep this choice in the side_story field.

Library groups matching editions under one title in Grid and Table.
Select the title to see each edition, or turn off Group editions to see
separate entries. Ownership, spending and release dates stay separate.

Shelf matches titles and authors, ignoring format labels such as (LN).
A blank author can match when there is no conflicting author. Audiobooks
keep their own artwork first, then use the same numbered book or light
novel cover, then series artwork. A headphones badge marks recordings.
This also works for existing entries without an ISBN.

## Audiobooks

When an audiobook has parts 3.1 and 3.2 and no separate volume 3, Shelf
counts them together as volume 3. All consecutive parts must be owned for
that volume to count as owned. The recordings keep their original numbers,
dates and prices. A lone decimal such as 3.5 still counts as a side story.

Expand Tracked series and choose Refresh all to check active audiobook
series. Paused and dropped series are skipped. Use Refresh on a single row
to check it separately. Settings > Updates > Update all series covers the
whole library, including active audiobook series.

Choose Mark series bought on a tracked row or a series page. Review the
volumes and confirm the count. Undated volumes are included. Future releases
and pre-orders are optional. This updates only the listed volumes in that
edition. It keeps recorded prices and purchase dates, leaves unknown ones
blank and does not place an order or mark the series complete.

Audiobook releases show Audible UK directly. Shelf checks AudioSilo for
the selected recording's UK ASIN in small batches when you track or refresh
a series and during daily updates. Search Audible UK opens a title search
when the recording has no UK match. Edit a volume to save a direct link.
Saved links take priority. Other editions keep their usual shop links.

Track series downloads available AudioSilo artwork in the background. No ISBN or matching book in your library is
required. For older entries, use Refresh under Tracked series or Find covers
on the series page. If artwork is missing, Shelf can also look up a book
cover on Open Library by exact title and author. This can differ from the
recording's artwork. Saved covers and audio release dates are preserved.

### Follow a series by name

1. Choose **Audiobooks** or **Find books > Find audiobook series**. Type a series name, book title or full Audible UK or US series link and select **Search**. Shelf extracts the name from a link and keeps a clean Audible link. A bare series ASIN has no name to search.
2. Select **Preview**. Check the language and volume list. When there are several recordings, choose the narrator or edition you want.
3. Select **Track series**. Shelf creates a separate audiobook series and puts the listed recordings on your wishlist. You can also use **Save to** to link an existing audiobook series without changing the volumes already entered. Expand **Tracked series** to see the latest and next releases and recent changes. Select the heading again to hide the list. **Refresh** checks one series even when automatic updates are paused.

The daily update and **Update all series** check linked series for new numbered recordings and changed dates. Shelf keeps dates you entered, skips deleted volumes and leaves existing editions alone. Turn off **Update automatically** to pause or select **Unlink** to stop following. A full backup keeps these links. CSV and JSON transfer the books without the link.

Shelf searches [AudioSilo Meta](https://meta.audiosilo.app/docs/api/) by title and checks its listening guide by series ID. It uses the catalogue's factual metadata. Unnumbered items, bundles with number ranges and entries without recordings are skipped. Coverage and dates vary by edition. **Check Audible UK** opens a search in your browser only when clicked. Shelf does not sign into Audible or check its prices.

### Moving from Audiobook Series Tracker

In **Audiobooks**, expand **Review subscriptions from Audiobook Series Tracker** and choose its exported `audiobook-subscriptions.csv`. Use **Search** beside a title, then **Preview** and **Track series**. This is a review list. The CSV contains summaries without volume numbers. Shelf uses the selected catalogue recordings for dates and titles. The original status and summary are displayed for reference only.

### Add a release manually

1. Open **Upcoming** and choose **Track audiobook**. Pick a standalone title, a new series or an existing audiobook series.
2. Enter the title or volume number. Add the narrator, audio release date and recording identifiers if known. An Audible ASIN adds a product link only. Choose **Wishlist** or **Pre-order**, then **Track release**.
3. Choose **Audiobooks** and **All** to see dated and unannounced recordings. Use **Set date** or **Edit** to update a release. Search by narrator in **Library**.

You can keep the print edition under the same title. Each edition has its own dates, purchases and hidden releases. Use **Digital** for downloads and **Physical** for discs. Shelf can look up blank dates and covers by audiobook ISBN. The daily update rechecks upcoming wishlist and pre-order dates it filled from an audiobook ISBN. Dates you enter are kept. Shelf keeps print lists separate from audio releases. For imports use `media_type` = `audiobook` and the optional `narrator` column.

## Upcoming releases

**Hide** keeps one volume out of Upcoming and the dashboard. **Show hidden**, at the bottom of the page, brings it back. Series marked Completed, or where you own every volume, are left out, except for books you pre-ordered.

## Covers

Covers come from the shops chosen under **Shop prices from** (by ISBN), Open Library, and Google Books if you add a key. With Poland chosen, Shelf also searches Świat Książki by title, and Yatta for Polish manga and light novels. A title match must have the same name and number. **Find covers** on a series page looks again straight away; otherwise missing ones are tried weekly.

## Prices

Shelf only checks prices when you ask: **Check prices** on a series page, **Show prices** in Find books, or **Check all prices** in Settings for every book you still want. Books need an ISBN. Older prices show the day they were checked. Choose the shops under **Settings > Shop prices from**:

| Choice | Shops |
|---|---|
| Poland | Świat Książki, in złoty |
| United Kingdom | The cheaper of Travelling Man (manga and comics) and Books2Door (all kinds), in pounds. Books in stock come first |
| Both | Polish editions from Świat Książki, everything else from the UK shops |

It starts out matching **Where you buy**, and doesn't change your currency or which editions Shelf looks for. UK shops don't sell Polish editions, so those show no UK price. Shop prices never count as money spent, and prices are never converted.

## Bookshop links

For each shop, Shelf uses the exact link you saved, then the product link, then a search by ISBN, or by title and volume when there is no ISBN.

Reorder, edit, add or switch off shops in **Settings**.

## Import format

Export a CSV to get the full set of columns. Only `series_title` is required, and rows with a volume need `volume_number`. Importing shows a preview first, updates what matches, never deletes anything, and leaves existing values alone where the file is blank. If any row has a problem, nothing is imported.

## Project layout

```
app/                  Python backend (Starlette + SQLite)
  main.py             routes, login check, security headers
  books.py            search by author, title or ISBN
  prices.py           current shop prices
  pictures.py         covers by title, for Polish editions
  poland.py           National Library of Poland and e-ISBN
  grouping.py         books into a series, and out again
  domain.py           volume numbers, money, ISBNs, gap detection
  models.py           input validation
  repo.py             reads and writes
  stats.py            totals and release radar
  links.py            bookshop link builder and default shops
  transfer.py         CSV and JSON import/export
  discover.py         finds and follows a series' volume list
  wiki.py             reads volume lists from Wikipedia pages
  providers.py        Google Books, Open Library, AniList lookups
  covers.py, jobs.py  cover storage; daily backup and lookups
  auth.py, seed.py    login; sample data
  migrations/         numbered SQL files, applied on start
web/                  React + TypeScript + Tailwind interface
tests/                backend tests
windows/              Windows installer and package.py, which makes the zip
shelf_windows.py      starts Shelf in its own window on Windows
Dockerfile            three-stage build
entrypoint.sh         sets file ownership, then drops root
docker-compose.yml    the Portainer stack
```

## API

All under `/api`. Writes need the header `X-Shelf: 1`. Prices are whole pence.

| Route | Methods |
|---|---|
| `/health` | GET |
| `/session`, `/login`, `/logout` | GET, POST, POST |
| `/overview`, `/stats`, `/upcoming?days=90` | GET |
| `/series`, `/series/{id}` | GET, POST; GET, PATCH, DELETE |
| `/series/{id}/range` | POST, e.g. `{"range": "1-6, 8", "status": "owned"}` |
| `/series/{id}/covers` | POST |
| `/series/{id}/hide` | POST, e.g. `{"number": "5", "hidden": true}` |
| `/series/{id}/prices`, `/series/group`, `/volumes/{id}/take-out` | POST |
| `/prices` | POST |
| `/books?q=&by=author&lang=pl`, `/books/add`, `/books/prices` | GET; POST; POST |
| `/series/{id}/find`, `/series/{id}/source` | POST; POST, DELETE |
| `/volumes`, `/volumes/{id}` | POST; GET, PATCH, DELETE |
| `/purchase` | POST |
| `/series/{id}/cover`, `/volumes/{id}/cover` | POST, DELETE |
| `/settings` | GET, PUT |
| `/lookup/isbn/{isbn}`, `/lookup/series?q=`, `/lookup/refresh` | GET; GET; GET, POST |
| `/export/csv`, `/export/json`, `/export/backup.zip` | GET |
| `/import?filename=x.csv&dry_run=1` | POST |

## Development

Python 3.11 or newer and Node.js 22 or newer.

```
pip install -r requirements-dev.txt
cd web && npm install && npm run build && cd ..
python -m uvicorn app.main:app --reload --port 8000
python -m pytest
python windows/package.py        # makes dist/Shelf-Windows.zip
python windows/package.py --build-on-install  # makes dist/Shelf-Windows-Setup.zip without local npm
```

Every push to `main` runs the tests, starts the Docker image, and installs and removes Shelf on a real Windows machine.

**To release:** change `VERSION` in `app/config.py`, describe the changes in `CHANGELOG.md`, and push to `main`. If the tests pass, the workflow publishes the Docker image and a release with the downloads. Pushes that keep the same version are only tested.

## Privacy and the sites Shelf uses

Shelf has no analytics or required account. Lookups send a title, author, ISBN, publisher prefix or the catalogue identifier of a linked series.

| Site | For |
|---|---|
| AudioSilo Meta | Audiobook series names, numbered recordings, narrators and release dates |
| National Library of Poland, e-ISBN, Wikipedia | Volume lists, ISBNs and dates |
| AniList, Open Library, Google Books (with your own key) | Authors, search and covers |
| Świat Książki, Travelling Man, Books2Door | Covers, and prices when you ask |
| Yatta | Covers of Polish manga and light novels |

It asks slowly, and looks for missing covers at most weekly unless you press a button. To stop automatic lookups, turn off the daily check in **Settings**. Shelf is not connected to or endorsed by any of these sites, and any of them can change or stop working. Covers belong to their publishers. If you run one of these sites and would like Shelf to stop using it, please open an issue.

## About

Shelf was built with a lot of help from an AI assistant (Claude). It has automated tests, but it is a hobby project, so keep backups.

Released under the [MIT licence](LICENSE). Licences of the parts it includes are in [licenses.txt](web/public/licenses.txt). See [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue.
