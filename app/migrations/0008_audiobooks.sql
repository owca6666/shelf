-- Rebuild the parent table to extend the media type constraint.
CREATE TABLE series_new (
  id            INTEGER PRIMARY KEY,
  title         TEXT NOT NULL,
  media_type    TEXT NOT NULL CHECK (media_type IN ('light_novel','manga','other','audiobook')),
  status        TEXT NOT NULL CHECK (status IN ('ongoing','completed','hiatus','dropped')),
  publisher     TEXT NOT NULL DEFAULT '',
  author        TEXT NOT NULL DEFAULT '',
  demographic   TEXT NOT NULL DEFAULT '',
  notes         TEXT NOT NULL DEFAULT '',
  total_volumes INTEGER CHECK (total_volumes IS NULL OR total_volumes BETWEEN 1 AND 2000),
  cover_file    TEXT,
  is_sample     INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  updated_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  source        TEXT,
  auto_update   INTEGER NOT NULL DEFAULT 1 CHECK (auto_update IN (0,1))
);
INSERT INTO series_new SELECT * FROM series;
DROP TABLE series;
ALTER TABLE series_new RENAME TO series;
CREATE UNIQUE INDEX series_identity ON series (title COLLATE NOCASE, media_type);

ALTER TABLE volumes ADD COLUMN narrator TEXT NOT NULL DEFAULT '';
