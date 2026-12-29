-- Off keeps the usual numbering rules, including split audiobook volumes.
ALTER TABLE volumes ADD COLUMN side_story INTEGER NOT NULL DEFAULT 0 CHECK (side_story IN (0, 1));
