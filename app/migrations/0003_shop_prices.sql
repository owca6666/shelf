-- The latest price seen in a shop. Separate from what you paid (price_paid) and the cover price (rrp).
ALTER TABLE volumes ADD COLUMN shop_price INTEGER;
ALTER TABLE volumes ADD COLUMN shop_currency TEXT;
ALTER TABLE volumes ADD COLUMN shop_name TEXT;
ALTER TABLE volumes ADD COLUMN shop_url TEXT;
ALTER TABLE volumes ADD COLUMN shop_stock INTEGER;
-- When a shop was last asked, whether or not it had the book.
ALTER TABLE volumes ADD COLUMN shop_checked TEXT;
-- Run the daily check again right after this update, so prices and authors appear straight away.
DELETE FROM settings WHERE key='last_update';
