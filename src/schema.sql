-- ESPC Edinburgh listings. One row per listing, one snapshot per scrape run.
-- shortcut: INTEGER PRIMARY KEY is SQLite-only, switch to GENERATED ... AS IDENTITY if we move to Postgres.
-- NULL means "not found on the page". There are no 'unknown' strings.

CREATE TABLE IF NOT EXISTS listings (
    id            INTEGER PRIMARY KEY,
    url           TEXT NOT NULL UNIQUE,   -- canonical ESPC URL, no query string
    address       TEXT,
    postcode      TEXT,                   -- full postcode, from the URL
    postcode_district TEXT,               -- e.g. EH5, for area price comparisons
    lat           REAL,                   -- from postcode lookup
    lon           REAL,
    bedrooms      INTEGER CHECK (bedrooms >= 0),
    property_type TEXT CHECK (property_type IN ('flat', 'house', 'maisonette', 'bungalow', 'studio')),
    floor_level   TEXT CHECK (floor_level IN ('basement', 'ground', 'first', 'second', 'third', 'fourth_plus')),
    floor_area_m2 REAL CHECK (floor_area_m2 > 0),
    epc_rating    TEXT CHECK (epc_rating IN ('A', 'B', 'C', 'D', 'E', 'F', 'G')),
    council_tax_band TEXT CHECK (council_tax_band IN ('A', 'B', 'C', 'D', 'E', 'F', 'G', 'H')),
    tenure        TEXT,                   -- as shown, e.g. Freehold, Leasehold, Feu
    bathrooms     INTEGER CHECK (bathrooms >= 0),
    has_garden    INTEGER CHECK (has_garden IN (0, 1)),
    has_balcony   INTEGER CHECK (has_balcony IN (0, 1)),
    key_features  TEXT,                   -- raw text, kept so we can re-parse without re-scraping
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

-- Distance from a listing to one of your places (work, gym, friend, venue). Places live in config/places.yaml.
CREATE TABLE IF NOT EXISTS listing_distances (
    listing_id      INTEGER NOT NULL REFERENCES listings(id),
    place_name      TEXT NOT NULL,
    place_kind      TEXT NOT NULL CHECK (place_kind IN ('work', 'gym', 'friend', 'supermarket', 'coffee', 'wine', 'beer', 'pub')),
    straight_line_m INTEGER NOT NULL CHECK (straight_line_m >= 0),
    walk_min        REAL CHECK (walk_min >= 0),   -- NULL until routed, only done for shortlisted listings
    PRIMARY KEY (listing_id, place_name)
);

-- One row per scrape run: how many detail pages were parsed and how many had each core field. Falling rates mean ESPC changed its layout.
CREATE TABLE IF NOT EXISTS scrape_runs (
    observed_at TEXT PRIMARY KEY,
    pages_parsed INTEGER NOT NULL,
    fill_rates  TEXT NOT NULL             -- JSON, e.g. {"price": 1.0, "postcode": 1.0}
);
