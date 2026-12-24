CREATE TABLE series (
  id            INTEGER PRIMARY KEY,
  title         TEXT NOT NULL,
  media_type    TEXT NOT NULL CHECK (media_type IN ('light_novel','manga','other')),
  status        TEXT NOT NULL CHECK (status IN ('ongoing','completed','hiatus','dropped')),
  publisher     TEXT NOT NULL DEFAULT '',
  author        TEXT NOT NULL DEFAULT '',
  demographic   TEXT NOT NULL DEFAULT '',
  notes         TEXT NOT NULL DEFAULT '',
  total_volumes INTEGER CHECK (total_volumes IS NULL OR total_volumes BETWEEN 1 AND 2000),
  cover_file    TEXT,
  is_sample     INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  updated_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE UNIQUE INDEX series_identity ON series (title COLLATE NOCASE, media_type);

-- number_milli: volume number x 1000, so 14.5 is stored as 14500 and sorts and compares exactly.
-- price_paid / rrp: integers in the currency's minor unit (pence). Never floats.
CREATE TABLE volumes (
  id             INTEGER PRIMARY KEY,
  series_id      INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
  number_milli   INTEGER NOT NULL CHECK (number_milli >= 0),
  title          TEXT NOT NULL DEFAULT '',
  format         TEXT NOT NULL CHECK (format IN ('physical','digital')),
  status         TEXT NOT NULL CHECK (status IN ('owned','preorder','wishlist','missing')),
  isbn13         TEXT,
  isbn10         TEXT,
  asin           TEXT,
  release_date   TEXT,
  purchase_date  TEXT,
  price_paid     INTEGER CHECK (price_paid IS NULL OR price_paid >= 0),
  rrp            INTEGER CHECK (rrp IS NULL OR rrp >= 0),
  currency       TEXT NOT NULL,
  purchased_from TEXT NOT NULL DEFAULT '',
  store_urls     TEXT NOT NULL DEFAULT '{}',
  notes          TEXT NOT NULL DEFAULT '',
  cover_file     TEXT,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  updated_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  UNIQUE (series_id, number_milli, format)
);
CREATE INDEX volumes_release ON volumes (release_date);
CREATE INDEX volumes_isbn13 ON volumes (isbn13);

CREATE TABLE stores (
  id               INTEGER PRIMARY KEY,
  key              TEXT NOT NULL UNIQUE,
  name             TEXT NOT NULL,
  enabled          INTEGER NOT NULL DEFAULT 1,
  position         INTEGER NOT NULL,
  search_template  TEXT NOT NULL,
  product_template TEXT NOT NULL DEFAULT ''
);

CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
