# STATUS

Goal: a clean ESPC (Edinburgh only) listings database. No PDFs, no alerts, no scoring yet.
Branch: refactor/repo-sweep. Baseline on main: 30 tests pass.

## Milestones
1. [hit] Schema v2 (src/schema.sql, 9 tests): `listings` (one row per ESPC URL) + `listing_snapshots` (price, date, one row per run). Plain SQL.
2. [hit] Parser: src/listing_parser.py, 4 tests on 5 saved pages.
3. [hit] Scraper (src/scraper.py, src/listings_db.py): writes listings.db, skips detail fetch for known listings with unchanged price. Live run: 35 listings in 33s, rerun 5s.
4. [open] Cut parked code: bot, notifier, scoring, preferences, explainer, Gemini parser, financial engine, PDF extractor, their tests, config and deps.
5. [open] Trim README and docs to match. Delete the old `db.py` queries nobody calls.

## Now
Scraper done. Old pipeline (main.py, bot, scoring, etc.) no longer imports, so tests/test_bot.py fails until it is cut. Waiting for your OK to cut (next milestone).

## Next
Cut parked code, then step 4 of the plan: places.yaml, postcode lookup and distances.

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
- No systemd units are installed on this machine (checked user and system), so cutting the old pipeline breaks nothing live.
