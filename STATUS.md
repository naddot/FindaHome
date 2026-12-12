# STATUS

Goal: a clean ESPC (Edinburgh only) listings database. No PDFs, no alerts, no scoring yet.
Branch: refactor/repo-sweep. Baseline on main: 30 tests pass; now 17 (old pipeline tests cut).

## Milestones
1. [hit] Schema v2 (src/schema.sql, 9 tests): `listings` (one row per ESPC URL) + `listing_snapshots` (price, date, one row per run). Plain SQL.
2. [hit] Parser: src/listing_parser.py, 4 tests on 5 saved pages.
3. [hit] Scraper (src/scraper.py, src/listings_db.py): writes listings.db, skips detail fetch for known listings with unchanged price. Live run: 35 listings in 33s, rerun 5s.
4. [hit] Parked code cut (bot, notifier, scoring, preferences, explainer, Gemini, PDFs, old db, CLI, systemd, scripts). Kept src/financial_engine.py (LBTT only) and config/preferences.yaml.
5. [hit] README, CLAUDE.md, .env.example, requirements trimmed. 17 tests pass.

## Now
Plan step 4 built: src/places.py geocodes listings (postcodes.io bulk) and stores straight-line distances. Waiting on config/places.yaml (your real postcodes).

## Next
1. Your places.yaml. 2. Shortlist command: filters, price per m2 vs district median, cash needed (reuse calculate_ftb_lbtt), CSV. 3. Walking minutes for shortlisted listings only (OSRM works). 4. Raise MAX_PAGES_TO_SCRAPE.

## Findings and decisions
- Decided: ESPC only, Edinburgh only, PDFs later, notifications later.
- `src/db.py` is 953 lines. Most of it serves the bot and scoring tables.
- Scraper fetches every detail page on every run, even for known listings.
- Scraper has a broad `except Exception` that hides failures, and it imports scoring for neighbourhood names.
- The `neighborhood_canonical` mapping lives in `scoring.py` and `config.py`. Keep only if we want area grouping.
- Parked code stays in git history on `main`.
- Decided: skip OSM area counts for now (Overpass blocked). Venue list from the user covers "character".
- Step 0 (09/12/2026): postcodes.io works (lat, lon, ward, LSOA). OSRM walking route works (routing.openstreetmap.de; 5.3km took 71 min on foot, as expected). Overpass: main server says this IP is permanently banned, two mirrors return a database error. Area counts from OSM are blocked until we pick a source (local Geofabrik Scotland extract, or retry later).
- Plan file: ~/.claude/plans/and-yes-we-ve-got-delightful-moore-of-d3999b31-f7eb-4e58-bfd9-88a1ae5eb6d7.md
- Parser (10/12/2026): has_garden and has_balcony are 1 or NULL, never 0, because the features text cannot prove absence. floor_level is NULL for "upper"/"lower" flats. Old parse_* functions in scraper.py are now duplicates, delete when the scraper is rewritten.
- Scraper (10/12/2026): 3 pages is 35 distinct listings, not 60 (12 per page, promoted ones repeat). Fill rates on 35: floor area 29, EPC 34, council tax 31, tenure 31, floor level 16, garden 13, balcony 2. Raise MAX_PAGES_TO_SCRAPE for the fair-price medians.
- No removal tracking yet: `status` stays 'active', use last_seen. A garage listing sneaks in (property_type NULL).
- Fill-rate guard (12/12/2026): each run records core-field fill rates in scrape_runs and raises ParserBroken below 80% (needs 5+ parsed pages). Live: price, postcode, bedrooms, EPC 100%, council tax 87% over 23 pages. Council tax is closest to the threshold. The scraper cannot rebuild its own parser, so a failure means ask Claude to rebuild src/listing_parser.py.
- Places (12/12/2026): 58 listings measured against 4 example places, test only, rows deleted afterwards. The bulk postcode lookup took about 45s that run (57 postcodes), slower than expected, cause unchecked. Distances rewrite on every run, lat/lon cached on the listing.
