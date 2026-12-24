-- Releases you chose not to see under Upcoming. Kept by number, because the next volume may have no record yet.
CREATE TABLE hidden_releases (
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    number_milli INTEGER NOT NULL,
    PRIMARY KEY (series_id, number_milli)
) WITHOUT ROWID;
-- Renumbering a book, or moving it in or out of a series, keeps it hidden.
CREATE TRIGGER hidden_follows_volume AFTER UPDATE OF series_id, number_milli ON volumes
WHEN old.series_id != new.series_id OR old.number_milli != new.number_milli
BEGIN
    UPDATE OR REPLACE hidden_releases SET series_id = new.series_id, number_milli = new.number_milli
    WHERE series_id = old.series_id AND number_milli = old.number_milli;
END;
