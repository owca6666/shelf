# Shelf

Track books, manga, light novels and audiobooks on **Windows 11** or a **Docker** server. See which volumes you own, what you missed and when the next recording comes out. Your library stays on your computer or server.

[**Download for Windows**](https://github.com/owca6666/shelf/releases/latest/download/Shelf-Windows.zip) · [**Docker Compose**](https://github.com/owca6666/shelf/releases/latest/download/docker-compose.yml) · [**Portainer setup**](#docker-or-portainer) · [**Release notes**](../../releases/latest)

![Shelf dashboard with the next release, spending, collection progress and recently added titles](docs/dashboard.png)

## Explore Shelf

| What you want to do | Where to start |
| --- | --- |
| Add a book or series | Search **Find books** by title, author or ISBN. Enter several volumes at once with a range such as `1-6, 8-10`. |
| Find a missing volume | In **Library**, turn on **Has gaps**. Entering `1-6, 8-10` flags volume 7. |
| Track an audiobook | Search **Audiobooks** by series, title or Audible series link. Preview the recordings and choose a narrator. |
| Plan purchases | **Upcoming** shows dated releases, pre-orders and what came out recently. **Next to get** lists the next volume of each series. Hide individual entries you want to skip. |
| Track costs | The **Dashboard** separates spending from pre-orders. Compare bookshop prices on demand in Poland or the UK. |

New to Shelf? Select **Try sample data** on the empty dashboard. Remove it later under **Settings → Sample data**. The interface is in English. Polish shops and editions are the default. Choose **Settings → Where you buy** to switch to the UK.

## Screenshots

The screenshots use a fictional library with sample prices and release dates. Select an image to enlarge it.

| [Grouped library](docs/library.png) | [Audiobook releases](docs/audiobooks.png) |
| --- | --- |
| [![Grid of titles with separate progress for book and audiobook editions](docs/library.png)](docs/library.png) | [![Tracked audiobook series with refresh controls and release dates](docs/audiobooks.png)](docs/audiobooks.png) |

| [Inside a series](docs/series.png) | [Upcoming releases](docs/upcoming.png) |
| --- | --- |
| [![A series in grid view with its missing volume highlighted](docs/series.png)](docs/series.png) | [![Release list with pre-orders, dates and purchase controls](docs/upcoming.png)](docs/upcoming.png) |

[Library and progress](#library-and-progress) · [Audiobooks](#audiobooks) · [Backups and transfers](#backups-and-transfers) · [Developer reference](#developer-reference)

## Install

### Windows 11

1. Download [Shelf-Windows.zip](https://github.com/owca6666/shelf/releases/latest/download/Shelf-Windows.zip) and choose **Extract All**.
2. Open **Shelf for Windows** and run **Install Shelf.cmd**. Setup needs an internet connection and can install Python if it is missing.
3. Shelf opens automatically. Use the desktop shortcut next time. Closing the last window stops Shelf.

To update, make a [full backup](#backups-and-transfers), close Shelf and run the new installer. Your library stays in `%LOCALAPPDATA%\Shelf\data`.

### Docker or Portainer

Download the [release compose file](https://github.com/owca6666/shelf/releases/latest/download/docker-compose.yml). It uses the published image `ghcr.io/owca6666/shelf:latest` for **amd64** and **arm64**. To stay on this release, set `SHELF_IMAGE` to `ghcr.io/owca6666/shelf:1.14.0`.

1. In Portainer, open **Stacks → Add stack**, name it `shelf` and select **Web editor**.
2. Paste the contents of `docker-compose.yml`. Under **Environment variables**, set `APP_PASSWORD` to a password of your choice. For UK defaults, set `DEFAULT_REGION` to `GB` before the first start.
3. Select **Deploy the stack**, then open `http://your-server:8420` using your server's address.

**Using the command line?** Save the release compose file in a folder, set `APP_PASSWORD` in a local `.env` file there and run `docker compose up -d`.

**Updating an existing stack?** Take a full backup first. Keep the existing data mount. In **Stacks → shelf → Editor**, select **Update the stack** and enable **Re-pull image** for the published image. With Compose, run `docker compose pull` followed by `docker compose up -d`. Keep the `shelf_data` volume when removing or recreating a container.

<details>
<summary>Build the image yourself</summary>

- In Portainer, go to **Images → Build a new image → Upload** and upload [shelf-portainer-build.tar.gz](https://github.com/owca6666/shelf/releases/latest/download/shelf-portainer-build.tar.gz). Name it `shelf:latest`, build it, then set `SHELF_IMAGE=shelf:latest` in the stack and leave **Re-pull image** off.
- From a checkout, run `docker build -t shelf:latest .` in the folder containing `Dockerfile`, then `docker compose up -d` using the repository's compose file.

</details>

## Library and progress

Search by title, author or narrator. Select **Authors** to browse by author. Use **Make a series** to combine standalone books and set their order. To undo this for one book, open the volume and select **More details → Take out of series**.

**Group editions** brings matching titles and authors together in Grid and Table. Open a title to choose the book, light novel, manga or audiobook. Ownership, release dates, spending and hidden releases stay separate for each edition. Switch grouping off to see every entry separately.

- **Mark series bought** lets you review the volumes before saving. Undated volumes are included. Future releases and pre-orders are optional. Shelf keeps existing prices and purchase dates and leaves unknown ones blank.
- **Split audiobooks** keep their original numbers. If a series has 3.1 and 3.2 with no separate volume 3, owning both fills volume 3. Each recording keeps its own artwork, date and price.
- **Side stories** such as 4.5 count separately. Open a volume, tick **Mark as side story** and save to override automatic numbering. Clear it to restore the automatic rule. You can also mark a batch of new volumes.
- **Completion** uses the total you entered, or the highest main volume recorded so far. Dropped series are excluded from overall progress. Owning or pre-ordering a volume fills its gap. You can also mark a volume **Missing** yourself.

## Audiobooks

On desktop, select **Audiobooks**. On a phone, open **Upcoming → Audiobooks**.

1. Enter a series name, book title or full Audible UK or US series link. A series ASIN alone is insufficient. Select **Search**, then **Preview**.
2. Check the language and volume list. Choose the narrator or edition when more than one recording is available.
3. Select **Track series** to add the recordings to your wishlist. To link an existing audiobook series instead, select it under **Save to**. Shelf keeps the volumes you already entered.

Expand **Tracked series** to see the latest recording, the next release and recent changes. **Refresh all** checks active audiobook series and skips paused or dropped ones. **Refresh** checks a single series even when paused. **Settings → Updates → Update all series** covers the whole library.

Shelf uses [AudioSilo Meta](https://meta.audiosilo.app/docs/api/) for recording details. It keeps the selected recording on refresh, preserves dates you entered and skips deleted volumes. **Audible UK** opens the matching recording when a UK ASIN is available. Otherwise, **Search Audible UK** searches by title. Shelf never signs into Audible or checks its prices.

### Add a release manually

Select **Upcoming → Track audiobook** for a standalone book, a new series or a volume in an existing series. Choose **Wishlist** or **Pre-order**. Add the narrator, audio release date, ISBN or Audible ASIN if known. An ISBN is optional. Choose **Digital** for downloads or **Physical** for discs.

Use this option for unnumbered recordings and bundles with number ranges, which the automatic tracker skips. To see recordings awaiting dates, select **Audiobooks → All**. Search by narrator in **Library**.

### Moving from Audiobook Series Tracker

Expand **Review subscriptions from Audiobook Series Tracker** and choose `audiobook-subscriptions.csv`. The export contains series summaries. Use **Search** beside each title, check the recording list and select **Track series** to confirm the match.

## Upcoming releases

Filter by **30 days**, **90 days**, **Pre-orders** or **All**. **Recently released** shows what came out in the last 90 days, including volumes you own. Select **Hide owned** to leave those out. **Awaiting a release date** holds pre-orders and tracked audiobooks without a date.

**Next to get** has its own page: the volume after your newest one in each series, if it has no future release date. On desktop, select it in the left menu. On a phone, open **Upcoming → Next to get**.

Select **Mark as purchased** to record a purchase. **Hide** removes a release from Upcoming, Next to get and the dashboard. **Show hidden** lets you bring it back. Completed series stay out of Upcoming except for pre-orders. Standalone books can still appear.

## Covers

Shelf downloads available artwork in the background. **Find covers** on a series page retries missing images. You can also upload your own image or paste an image link in the editor.

Audiobooks prefer their saved artwork. If it's missing, Shelf can use the matching numbered book or light novel cover, then series artwork. A headphones badge identifies recordings. AudioSilo and Open Library can supply artwork without an ISBN. A book cover may differ from the recording's cover.

## Finding books

Search **Find books** by title, author or ISBN. Polish results come from the National Library of Poland and English ones from Open Library. An optional Google Books key adds results in both languages.

Use **Find volumes** to look for a volume list for a series already in your library. Shelf adds available ISBNs and dates and puts new volumes on your wishlist. When the match is uncertain or the series is a special edition, review the suggestions before applying one.

- **Poland** uses the National Library and publishers' e-ISBN registrations. Announcements depend on when a publisher registers a volume. The first search for a publisher may take a minute.
- **United Kingdom** uses English Wikipedia lists. Dates can reflect US publication. An update across many series can take several minutes.
- **Daily updates** check manga, light novels and linked series. Turn off **Edit → Update automatically** on a series to exclude it from scheduled and library-wide updates. You can still check it individually.

## Prices and spending

Shelf checks prices only when you choose **Check prices**, **Show prices** in Find books or **Check all prices** in Settings. Price checks need an ISBN. Select **Settings → Shop prices from** independently of your library region.

| Region | Price sources |
| --- | --- |
| Poland | Świat Książki in PLN |
| United Kingdom | Travelling Man and Books2Door in GBP, preferring in-stock offers |
| Both | Polish editions from Świat Książki and other editions from UK shops |

The dashboard totals what you paid for owned volumes and shows pre-orders separately. Books and audiobooks each have their own totals. It keeps currencies separate and never substitutes shop prices for missing purchase amounts.

Expand **Shop links** on a book release to see your enabled shops. Shelf prefers a saved product link, then a product page or a search by ISBN or title. Edit shop templates and their order in **Settings**.

## Backups and transfers

Open **Settings → Import and export**. Choose a format based on what you want to move.

| Format | What it keeps | How to use it |
| --- | --- | --- |
| CSV | Books, volume details, ownership, prices and side-story choices | Edit in a spreadsheet or choose **Import a file**. |
| JSON | Library records plus settings and shop templates | Choose **Import a file**, review the preview and select **Import**. |
| Full backup ZIP | SQLite database, tracked series links and saved cover images | Restore the files directly while Shelf is stopped. |

**Moving between Windows and Docker?** Use a full backup to keep covers and tracked series links. **Import a file** accepts CSV and JSON only. Those formats merge records into your library and leave out the catalogue links.

1. Download **Full backup** from the source. Back up the destination too if it already has a library.
2. Close the Windows app or stop the destination container. Save a separate copy of its current data folder before replacing anything.
3. Extract `shelf.db` and `covers/` directly into the destination data folder. On Windows, use `%LOCALAPPDATA%\Shelf\data`. In Docker, use the volume or host folder mounted at `/app/data`. Move any old `shelf.db-wal` and `shelf.db-shm` out of that folder before starting Shelf.
4. Start Shelf and check your titles and covers. A full restore replaces the destination library.

Shelf makes daily database backups and copies the database before a schema upgrade. Download a full backup separately to keep the cover files too.

## Import format

Export a CSV to get the full set of columns. Only `series_title` is required, and rows with a volume need `volume_number`. Importing shows a preview first, updates what matches, never deletes anything, and leaves existing values alone where the file is blank. If any row has a problem, nothing is imported.

## Docker storage

The container keeps its library, cover folder, daily database backups and session key under `/app/data`. To use a host folder, replace `shelf_data:/app/data` with a mount such as `/srv/shelf:/app/data`. Use a local disk for the SQLite database and avoid NFS or SMB shares.

The container starts as root to set folder ownership, then runs under `PUID` and `PGID`. Run `id` on the server to find the values for your user. For access outside your home network, set `APP_PASSWORD` and use a reverse proxy with HTTPS.

## Environment variables

| Variable | Default | What it does |
|---|---|---|
| `APP_PASSWORD` | empty | Requires this password to sign in. Empty means no login. Changing it signs every device out. |
| `SHELF_PORT` | `8420` | Port on your server |
| `TZ` | `Europe/Warsaw` | Decides what counts as "today" |
| `PUID` / `PGID` | `1000` | Owner of the data files |
| `DEFAULT_REGION` | `PL` | `PL` or `GB` for shops, currency and which editions to look for. Used on first start only. Change it later in Settings. |
| `SEED_SAMPLE_DATA` | `false` | `true` adds three sample series on first start |
| `BACKUP_KEEP` | `7` | Daily database backups to keep |
| `GOOGLE_BOOKS_API_KEY` | empty | Optional. Finds more covers and books. You can also type it in Settings instead. |
| `SHELF_IMAGE` | the published image | Use another image, such as one you built |

Additional options include `DEFAULT_CURRENCY` (the region's own), `SESSION_DAYS` (30), and `FORWARDED_ALLOW_IPS`, which should be your reverse proxy's address so that login limits apply per visitor. Add them to the `environment` block if you need them.

## Privacy and the sites Shelf uses

Shelf has no analytics or required account. Online lookups can send a title, author, ISBN, publisher prefix or catalogue identifier. Shelf downloads artwork from the image hosts listed by its sources.

| Site | For |
|---|---|
| AudioSilo Meta | Audiobook series names, numbered recordings, narrators, release dates, artwork and recording identifiers |
| National Library of Poland, e-ISBN, Wikipedia | Volume lists, ISBNs and dates |
| AniList, Open Library, Google Books (with your own key) | Authors, search and covers |
| Świat Książki, Travelling Man, Books2Door | Covers and on-demand prices |
| Yatta | Covers of Polish manga and light novels |

It asks slowly, and looks for missing covers at most weekly unless you press a button. To stop automatic lookups, turn off the daily check in **Settings**. Shelf is not connected to or endorsed by any of these sites, and any of them can change or stop working. Covers belong to their publishers. If you run one of these sites and would like Shelf to stop using it, please open an issue.

## Developer reference

Python 3.11 or newer and Node.js 22 or newer.

```
pip install -r requirements-dev.txt
cd web && npm install && npm run typecheck && npm run build && cd ..
python -m pytest -q
python -m uvicorn app.main:app --reload --port 8000

# Windows packaging options
python windows/package.py        # makes dist/Shelf-Windows.zip
python windows/package.py --build-on-install  # makes dist/Shelf-Windows-Setup.zip without local npm
```

Every push to `main` runs the tests, starts the Docker image, and installs and removes Shelf on a real Windows machine.

To release a version, change `VERSION` in `app/config.py`, describe the changes in `CHANGELOG.md`, and push to `main`. If the tests pass, the workflow publishes the Docker image and a release with the downloads. Pushes that keep the same version are only tested.

<details>
<summary>Project layout</summary>

```
app/                  Python backend (Starlette + SQLite)
  main.py             routes, login check, security headers
  audio.py            audiobook series, recordings and Audible matches
  editions.py         edition grouping and shared artwork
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
  covers.py, jobs.py  cover storage, daily backup and lookups
  auth.py, seed.py    login, sample data
  migrations/         numbered SQL files, applied on start
web/                  React + TypeScript + Tailwind interface
tests/                backend tests
windows/              Windows installer and package.py, which makes the zip
shelf_windows.py      starts Shelf in its own window on Windows
Dockerfile            three-stage build
entrypoint.sh         sets file ownership, then drops root
docker-compose.yml    the Portainer stack
```

</details>

<details>
<summary>API routes</summary>

All under `/api`. Writes need the header `X-Shelf: 1`. Prices use each currency's smallest unit.

| Route | Methods |
|---|---|
| `/health` | GET |
| `/session`, `/login`, `/logout` | GET, POST, POST |
| `/overview`, `/stats`, `/upcoming?days=90` | GET |
| `/series`, `/series/{id}` | GET, POST, GET, PATCH, DELETE |
| `/series/{id}/range` | POST, e.g. `{"range": "1-6, 8", "status": "owned"}` |
| `/series/{id}/covers` | POST |
| `/series/{id}/hide` | POST, e.g. `{"number": "5", "hidden": true}` |
| `/series/{id}/prices`, `/series/group`, `/volumes/{id}/take-out` | POST |
| `/prices` | POST |
| `/books?q=&by=author&lang=pl`, `/books/add`, `/books/prices` | GET, POST, POST |
| `/series/{id}/find`, `/series/{id}/source` | POST, POST, DELETE |
| `/volumes`, `/volumes/{id}` | POST, GET, PATCH, DELETE |
| `/purchase`, `/series/{id}/purchase` | POST |
| `/audio/series` | GET for search or preview, POST to track, refresh or review subscriptions |
| `/audio/refresh` | POST to refresh all active audiobook series, GET for progress |
| `/series/{id}/cover`, `/volumes/{id}/cover` | POST, DELETE |
| `/settings` | GET, PUT |
| `/lookup/isbn/{isbn}`, `/lookup/series?q=`, `/lookup/refresh` | GET, GET, GET, POST |
| `/export/csv`, `/export/json`, `/export/backup.zip` | GET |
| `/import?filename=x.csv&dry_run=1` | POST |

</details>

## About

Shelf was built with a lot of help from an AI assistant (Claude). It has automated tests, but it is a hobby project, so keep backups.

Released under the [MIT licence](LICENSE). Licences of the parts it includes are in [licenses.txt](web/public/licenses.txt). See [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue.
