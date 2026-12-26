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

UPCOMING
Click Hide on a book to keep it out of Upcoming and the dashboard. To bring it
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

MOVING FROM THE DOCKER VERSION
In the old Shelf: Settings > JSON. In this one: Settings > Import a file.
Leave "Also replace my settings and bookshops" unticked to keep the Polish shops.

UPDATE
Extract the new zip and run "Install Shelf" again. Your library is kept.

REMOVE
Run "Uninstall Shelf". Your library is kept unless you delete its folder.

IF IT DOESN'T START
Look at %LOCALAPPDATA%\Shelf\shelf.log
