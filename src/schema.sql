-- ESPC Edinburgh listings. One row per listing, one snapshot per scrape run.
-- shortcut: INTEGER PRIMARY KEY is SQLite-only, switch to GENERATED ... AS IDENTITY if we move to Postgres.
-- NULL means "not found on the page". There are no 'unknown' strings.

CREATE TABLE IF NOT EXISTS listings (
    id            INTEGER PRIMARY KEY,
    url           TEXT NOT NULL UNIQUE,   -- canonical ESPC URL, no query string
    address       TEXT,
    neighbourhood TEXT,
    bedrooms      INTEGER CHECK (bedrooms >= 0),
    property_type TEXT CHECK (property_type IN ('flat', 'house', 'maisonette', 'bungalow', 'studio')),
    floor_level   TEXT CHECK (floor_level IN ('basement', 'ground', 'first', 'second', 'third', 'fourth_plus')),
    status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'removed')),
    first_seen    TEXT NOT NULL,          -- ISO 8601 UTC
    last_seen     TEXT NOT NULL           -- ISO 8601 UTC
);

CREATE TABLE IF NOT EXISTS listing_snapshots (
    id          INTEGER PRIMARY KEY,
    listing_id  INTEGER NOT NULL REFERENCES listings(id),
    observed_at TEXT NOT NULL,            -- ISO 8601 UTC
    price       INTEGER CHECK (price > 0),
    price_text  TEXT,                     -- as shown on the page
    price_type  TEXT CHECK (price_type IN ('offers_over', 'fixed_price', 'offers_around')),
    UNIQUE (listing_id, observed_at)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_listing ON listing_snapshots(listing_id, observed_at);
