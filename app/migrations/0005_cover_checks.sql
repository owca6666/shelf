-- When every source was last asked for a picture of this book, so that ones still missing are tried again weekly.
ALTER TABLE volumes ADD COLUMN cover_checked TEXT;
-- Look for missing covers right after this update.
DELETE FROM settings WHERE key='last_update';
