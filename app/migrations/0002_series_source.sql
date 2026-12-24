-- source: JSON describing where a series' volume list comes from, so it can be kept up to date.
ALTER TABLE series ADD COLUMN source TEXT;
-- auto_date: the release date Shelf last filled in. While release_date still equals it, a moved
-- release can be followed; once you type your own date it is left alone.
ALTER TABLE volumes ADD COLUMN auto_date TEXT;
UPDATE settings SET value='true' WHERE key='auto_lookup';
