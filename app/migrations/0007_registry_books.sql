-- Publishers' lists from e-ISBN, Poland's ISBN registry, kept so that only changes are asked for.
-- prefix: the start of the ISBNs that belong to one publisher. read_on: last read in full. checked: last asked for changes.
CREATE TABLE registry_blocks (
    prefix TEXT PRIMARY KEY,
    read_on TEXT NOT NULL,
    checked TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE registry_books (
    isbn13 TEXT PRIMARY KEY,
    prefix TEXT NOT NULL REFERENCES registry_blocks(prefix) ON DELETE CASCADE,
    name TEXT NOT NULL,
    number_milli INTEGER,
    release_date TEXT,
    novel INTEGER NOT NULL,
    special INTEGER NOT NULL,
    publisher TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX registry_books_prefix ON registry_books (prefix);
CREATE INDEX registry_books_publisher ON registry_books (publisher);
-- Look for missing volumes right after this update.
DELETE FROM settings WHERE key='last_update';
