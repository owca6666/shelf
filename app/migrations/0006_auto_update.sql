-- Off: the daily update, and "Update all series", leave this series alone.
ALTER TABLE series ADD COLUMN auto_update INTEGER NOT NULL DEFAULT 1 CHECK (auto_update IN (0,1));
