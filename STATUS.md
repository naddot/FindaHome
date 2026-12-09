# STATUS

Goal: a clean ESPC (Edinburgh only) listings database. No PDFs, no alerts, no scoring yet.
Branch: refactor/repo-sweep. Baseline: 30 tests pass on main.

## Milestones
1. [hit] Schema v2 (src/schema.sql, 9 tests): `listings` (one row per ESPC URL) + `listing_snapshots` (price, date, one row per run). Plain SQL.
2. [open] Scraper writes only to the new schema. Parse saved HTML in tests, no live calls.
3. [open] Cut parked code: bot, notifier, scoring, preferences, explainer, Gemini parser, financial engine, PDF extractor, their tests, config and deps.
4. [open] Trim README and docs to match. Delete the old `db.py` queries nobody calls.

## Now
Schema v2 done (facts, postcode, lat/lon, distances table), 9 tests pass. Area counts dropped for now. Next: step 2, parser against saved listing pages.

## Next
Step 2: save 3 to 5 real listing pages as fixtures, rewrite fetch_listing_detail to fill the new columns.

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
