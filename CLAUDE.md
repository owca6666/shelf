# Shelf: notes for Claude Code

Tracker for books, manga, light novels and audiobooks: series, missing volumes, spending, upcoming releases, prices.
One codebase, two versions: a **Windows 11 app** and a **Docker image** (used through Portainer).
Repository: https://github.com/owca6666/shelf (public). State when written: **1.15.2**, 2 January 2027, 214 tests passing.
`README.md` is the user guide. This file is what you need to change the code.

## Rules from the owner

1. **Never push, publish or post anything to GitHub without asking first.** Pushing a new `VERSION` to `main` releases it to everyone. Finish and test the change, show the version number and release notes, then wait for a yes. A yes covers that push only.
2. **Never put an API key in code, tests, docs or chat.** The Google Books key is typed into Settings or set as `GOOGLE_BOOKS_API_KEY`. If one turns up, stop and say so without repeating it.
3. **Prices are only checked when a button is pressed.** Never in the daily update, after adding a book, or on search results.
4. **Keep both versions working**, and update `README.md` and `windows/README.txt` together.
5. Polish bookshops and Polish editions are the default. The UK is an option.
6. Not only manga: any book must be searchable by author, title or ISBN.
7. Closing the Windows app's window must stop it completely.
8. Completed series don't appear in Upcoming, except pre-orders. Single books are stored as completed but still appear. Any upcoming book can be hidden.
9. `LICENSE` names the owner's account. Leave it as it is.

## Commands

```
pip install -r requirements-dev.txt
cd web && npm install && npm run typecheck && npm run build && cd ..
python -m pytest -q
python -m uvicorn app.main:app --reload --port 8000     # serves web/dist, data in ./data
python windows/package.py                               # makes dist/Shelf-Windows.zip
```

`SEED_SAMPLE_DATA=true` with an empty `DATA_DIR` gives a sample library. Never test on the owner's real data folder. The frontend has no watch mode: rebuild after each change.

## Releasing (after a yes)

1. Raise `VERSION` in `app/config.py`.
2. Add a `## x.y.z` section to `CHANGELOG.md`. It becomes the release notes.
3. Push to `main`. `.github/workflows/release.yml` runs `test.yml` (tests, a real Docker run, a real Windows install), then publishes `ghcr.io/owca6666/shelf` and a release with `Shelf-Windows.zip`, `docker-compose.yml` and `shelf-portainer-build.tar.gz`.
4. Check that the run is green and the release has all three files.

A push that keeps the same version is only tested, unless that version's release is missing `Shelf-Windows.zip`: then it is published again. Don't create tags by hand. Portainer and Windows don't update themselves; the owner does that after a backup.

## How it is built

**Backend** (`app/`): Python, Starlette, uvicorn, pydantic, certifi and plain `sqlite3` (WAL). No ORM. Outside requests use `urllib` with `providers.TLS`, because Python on Windows may lack a site's root certificate.

| File | Holds |
|---|---|
| `main.py` | Routes, `Guard` (login, headers), `Windows` (stops the app with its last window) |
| `repo.py` | Reads and writes; `series_out` and `volume_out` shape what the API returns |
| `domain.py` | Volume numbers, ranges, money, ISBNs, gaps and progress |
| `models.py` | Validation. A field added to `SeriesIn` or `VolumeIn` also needs a migration |
| `stats.py` | Dashboard totals (`books` and `audiobooks` apart) and Upcoming; `_follows` decides which recorded volumes count as upcoming, and `upcoming` adds the next one to get and `recent`, the last 90 days (`RECENT`) |
| `db.py` | Connections, migrations and database backups |
| `jobs.py` | Daily update, cover lookups, price check, progress in `state` |
| `discover.py`, `poland.py`, `wiki.py` | Finding volume lists and applying them |
| `books.py` | Find books |
| `audio.py` | Audiobook series from AudioSilo Meta: search, preview, tracking, Audible UK links |
| `editions.py` | Groups matching titles for display and lends covers to audiobooks. Never saves either |
| `prices.py` | Swiat Ksiazki, Travelling Man, Books2Door |
| `pictures.py` | Covers by title: Yatta and Swiat Ksiazki |
| `covers.py` | Cover downloads and files. Has its own download code, which refuses private addresses |
| `providers.py` | HTTP helpers and the `Provider` base, which rests a failing source |
| `grouping.py`, `transfer.py`, `links.py` | Books into series and out; import and export; shop links and regions |
| `auth.py`, `config.py`, `seed.py` | Login; `VERSION` and environment settings; sample data |

**Frontend** (`web/src/`): React, TypeScript and Tailwind, bundled by our own `build.mjs` (esbuild plus Tailwind's `compile`). No UI or chart library. `state.tsx` holds the data and routing, `forms.tsx` the side panels, `ui.tsx` shared parts, `pages/` the screens. `NextToGet.tsx` and `Upcoming.tsx` share rows; `undated` decides which of the two lists a volume without a date. `AudioSearch.tsx` is the top of the Audiobooks page, `BuySeries.tsx` is **Mark series bought**.

**Windows:** `shelf_windows.py` runs the server on 127.0.0.1, port 8420 to 8429, and opens Edge with `--app`. `windows/setup.ps1` installs to `%LOCALAPPDATA%\Shelf`. Library in `data`, log in `shelf.log`. `package.py --build-on-install` makes a local test package that downloads Node on the PC and builds the screens there; releases don't use it.

## Things that are easy to break

- **Money** is whole minor units (`899`), never floats. Currencies are never converted or added together.
- **Volume numbers** are `number_milli`: 14.5 is `14500`. Only whole volumes count towards gaps and completion.
- **A single book** is a series with `total_volumes = 1` and `status = 'completed'` (`repo.is_single`). Anything that treats completed series specially must allow for that.
- **What the user typed wins.** `auto_date` records a date Shelf filled in; only those may be changed. `source.seen` stops the daily check from adding back a deleted volume.
- **Migrations** are numbered files in `app/migrations`, run in order, with a database copy made first. Never edit a released one; add the next number. `test_discover.py` rebuilds an old database, so new columns or tables on existing data must be dropped there too.
- **Special editions** (`discover.EDITION`) have their own ISBNs and numbering, so the ordinary edition's list is only offered for them, never used automatically.
- **Audiobooks** (`media_type = 'audiobook'`) never use print lists, print dates or title covers. `source.recordings` ties each number to a work, a recording and a volume: a refresh must never switch narrator, add back a deleted volume or change a typed date.
- **Split audiobooks:** 3.1 and 3.2 without a 3 count together as volume 3 (`domain.audiobook_parts`), for audiobooks only. `side_story` is set by hand and keeps a volume out of progress and gaps.
- **Migration 8** rebuilds `series`, so `db.migrate` turns foreign keys off for it; otherwise every volume would be deleted. A later migration that rebuilds a table needs the same.
- **`auto_update = 0`** leaves a series out of the daily update and "Update all series". Buttons on its own page still work.
- **`hidden_releases`** is kept by series and number, because the next volume may have no record. A trigger moves it when a volume is renumbered or moved.
- **Swiat Ksiazki returns unrelated books for ISBNs it doesn't know.** Always check with `same_book` (ISBN search) or the stricter `same_name` (title search).
- **Yatta** marks light novels "(LN)" when a manga shares the name. `from_yatta` handles this so the wrong cover isn't used.
- **Publishers' lists** from e-ISBN are saved in `registry_blocks` and `registry_books` (`poland.publisher_lists`). A list is read in full at first and every 30 days, otherwise only changes, at most once a day, and one full read per search. Blocks of 10,000 books or more are skipped. The registry doesn't say manga or novel, so never add its books to a light novel without asking.
- **UK shops** are asked only about ISBNs that don't start with 97883, using a cookie that keeps prices in pounds.
- **Covers and prices use the same shop search.** `_covers_by_isbn` must keep only the picture, or rule 3 is broken.
- **One failing source must not stop the rest.** `lookup_isbn` reports `answered`; a book is marked `cover_checked` only if every source could be asked.
- **Writes need the `X-Shelf: 1` header**, even with curl. In the Windows app the host must be 127.0.0.1 or localhost.
- **Links in the Windows app** go through `/api/open` to reach the default browser, because Edge would keep them.
- **Line endings:** `.sh` must be LF, `.cmd` and `.ps1` CRLF (`.gitattributes`). Keep `windows/README.txt` plain ASCII.
- **Tests never use the network.** `conftest.py` blocks `http_json`, `http_text` and opening a browser (`os.startfile` on Windows, `webbrowser` elsewhere), and sets the region to GB. It does not block `covers.fetch`, so a test that could download a cover must replace it. Use replies copied from the real site.

## Outside sites

Ask slowly, in small batches, and send only an ISBN (or its publisher part), title or author. For example, e-ISBN is asked about four books at a time with a pause between (`BATCH` and `PAUSE` in `poland.py`). A new source must allow automated access in its `robots.txt` and terms, and need no login or way around a block.

Checked in December 2026; check again before relying on it:

- **Amazon:** not used. Its conditions rule out scraping, and its API needs an affiliate account with recent sales.
- **TaniaKsiazka, Bonito, Blackwell's:** their rules keep automated tools out of search. Links only.
- **Empik, Gildia, Tantis:** showed bot checks. Links only.
- **e-ISBN:** use only its documented API (`api.xml`, no login), by ISBN or by a publisher's ISBN `prefix`. Its website search answers programs with "400 zapytanie należy wykonać ze strony": don't work around that. Some publishers register books months ahead (J.P. Fantastica), others only at release (Studio JG).
- **Wikipedia:** 10 requests a minute without contact details in the User-Agent, 200 with them. Shelf gives none, so `discover.Wikipedia.pace` keeps it to 9, and the daily update to 6. A contact address would be public to Wikipedia: ask the owner first.
- **AudioSilo Meta:** open data with a public API and no login; its `robots.txt` allows access. `audio.CATALOG.pace` keeps it to 30 requests a minute, and updates to 12.
- **Audible:** links only. A pasted series link is read for its title and never opened by Shelf.
- **Google Books:** gives no quota without a key, so it is skipped when there is none. Lists that come from it then can't be updated, and the update says so.

## Not verified yet

- On a real PC: Edge's window closing the app, and links opening in the default browser.
- A barcode scanner in the ISBN list.
- Live lookups from the owner's own server and PC. If covers or prices are missing, ask for an ISBN and the log.
- Whether the bookshops are happy with automatic cover lookups. Their full terms haven't been read.

## Working with the owner

Explain in plain language with short numbered steps, naming the exact buttons in Windows, Portainer or GitHub. Say what was tested and what wasn't. There are no open tasks.
