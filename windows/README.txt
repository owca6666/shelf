SHELF FOR WINDOWS 11

INSTALL
1. Right-click the zip and choose "Extract All".
2. Open the extracted folder and double-click "Install Shelf".
   If Windows says it protected your PC, click "More info", then "Run anyway".
   You see this because the app isn't signed by a company.
   If Windows blocks it completely: delete the extracted folder, right-click
   the zip, choose Properties, tick "Unblock", click OK, and extract again.
3. Shelf opens by itself. After that, use the Shelf icon on your desktop.

You need internet for the install. If Python is missing, it is installed for you.

The local Shelf-Windows-Setup.zip builds the interface during installation.
Extract it to a writable folder and run Install Shelf.cmd. Setup downloads
a temporary copy of Node.js and the web dependencies. It checks the Node.js
archive before use and removes the temporary build tools afterwards.
The regular Shelf-Windows.zip already includes the compiled interface.

USING IT
- Closing the window closes Shelf completely within a few seconds.
- Links to shops open in your default browser.
- It looks for new volumes, dates and covers, and makes a backup, the first
  time you open it each day.
- An announced Polish book appears if its publisher has registered it with
  e-ISBN. Otherwise you can add it yourself, with its release date.
- The first search for a Polish publisher can take up to a minute.
- Updating English series can take a few minutes, because Wikipedia limits how
  often Shelf may ask.
- Shops and currency are set to Poland. Change this in Settings > Where you buy.
- Shelf is only reachable from this computer, so it has no password.

FINDING BOOKS
Find books searches any kind of book by author, title or ISBN, in Polish or
English editions. Add a book to your wishlist or mark it as owned from there.

ADDING SEVERAL VOLUMES
Add volumes > Several at once, then type the volumes, such as 1-12. A box for
each ISBN appears. Paste a whole list into the first box to fill them all.

PRICES
Prices are only checked when you ask: Check prices on a series page, Show
prices in Find books, or Check all prices in Settings. They are never counted
as money you spent. Settings, "Shop prices from" chooses Polish shops, UK shops
or both. UK prices are for English editions.

COVERS
Covers are looked up as soon as a book has an ISBN. Polish manga and light
novels are also found by title and volume number. Find covers on a series page
looks again for the ones still missing. To use your own picture, open a volume,
then More details.

AUTHORS
Library > Authors lists everyone on your shelf. Click a name anywhere to see
all their books and series.

DASHBOARD AND NAVIGATION
Click View details to open the next release. Scroll Recently added sideways
to see more titles. Books and audiobooks each have their own row of totals.
Spending and gaps appear below. Click Audiobooks in the
sidebar, or Upcoming then Audiobooks in a narrow window. Expand Shop links
on a release to see the shops.

LIBRARY GROUPS AND COVERS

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

AUDIOBOOKS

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
Choose Audiobooks > Find an audiobook series. Enter a name, click Search
and then Preview. You can also search by book title or paste a full UK or US
Audible series link with a readable title. Shelf searches by the title.
Check the recordings and choose Track series to put them
on your wishlist. No ISBN is needed. Save to can link an existing audiobook
series. Existing volumes are kept. Expand Tracked series to see the latest
release, next date and recent changes. Select it again to hide the list.
Refresh checks one series even when paused.

Use Review subscriptions from Audiobook Series Tracker to open its exported
audiobook-subscriptions.csv. Search and preview each match. The file is a
review list only. Dates and titles come from the selected recordings.
Shelf sends the series name to AudioSilo Meta and uses its series ID to
check for new recordings and changed dates during updates. Use Unlink to
stop following or turn off Update automatically to pause. Full backups
keep the link. CSV and JSON do not. Dates and coverage vary by edition.
Check Audible UK opens a browser search. Shelf does not sign into Audible.

ADD A RELEASE MANUALLY
An optional Audible ASIN adds a product link to the recording on Audible UK.
1. Open Upcoming and click Track audiobook. Choose a standalone title, a new
   series or an existing audiobook series.
2. Enter the title or volume number. Add the narrator, audio release date and
   recording's ISBN if known. Choose Digital for downloads or Physical for discs.
   Select Wishlist or Pre-order and click Track release.
3. Choose Audiobooks and All to see releases, including those without a date.
   Use Set date or Edit to change a date. Search by narrator in Library.

Print and audio editions can share a title and keep separate dates and costs.
Shelf can look up missing dates and covers by audiobook ISBN. The daily update
rechecks upcoming wishlist and pre-order dates it filled from the ISBN.
Dates you enter are kept. Shelf keeps print and audio lists separate.
For imports use media_type audiobook and the optional narrator column.

UPCOMING AND NEXT TO GET
Recently released, in Upcoming, shows what came out in the last 90 days,
including volumes you own. Click Hide owned to leave those out.
Next to get, in the sidebar, lists the volume after
your newest one in each series, if it has no future release date. In a narrow
window, open Upcoming and click Next to get.
Click Hide on a book to keep it out of both pages and the dashboard. To bring it
back, use Show hidden at the bottom of the page. Series marked Completed, or
where you own every volume, are left out, except for books you pre-ordered.

LEAVING A SERIES OUT OF UPDATES
Open the series, click Edit and untick "Update automatically". Shelf then stops
looking for its new volumes, dates and covers. The buttons on the series page
still work. Settings lists the series you left out.

MAKING A SERIES FROM YOUR BOOKS
Library > Make a series, click the books, then Make a series again. Set the
name and order. To undo it for one book: open the series, click the book,
More details > Take out of series.

YOUR LIBRARY
Stored in %LOCALAPPDATA%\Shelf\data (paste that into File Explorer).
Backups are made daily in the "backups" folder there.

MOVING BETWEEN WINDOWS AND DOCKER
For a complete transfer, use Settings > Import and export > Full backup.
Back up the destination too. A full restore replaces its library.
Close Shelf or stop the destination container. Save a copy of its data
folder, then move the old shelf.db, shelf.db-wal, shelf.db-shm and covers
folder out of it if present. Extract shelf.db and covers from the ZIP into
the data folder shown above on Windows or the folder mounted at /app/data
in Docker. Start Shelf and check your titles, covers and tracked series.

To merge records instead, export JSON and choose Import a file on the
destination. Leave "Also replace my settings and bookshops" unticked to
keep your current settings. JSON leaves out cover files and catalogue links.

UPDATE
Extract the new zip and run "Install Shelf" again. Your library is kept.

REMOVE
Run "Uninstall Shelf". Your library is kept unless you delete its folder.

IF IT DOESN'T START
Look at %LOCALAPPDATA%\Shelf\shelf.log
