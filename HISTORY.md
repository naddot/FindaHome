# HISTORY

## 12/12/2026
- Step 4 (part 1): src/places.py, example places config, 3 tests, live check on 58 listings. Deleted old properties.db. Needs the user's real postcodes before it is useful.
- Fill-rate guard: scrape_runs table, ParserBroken error below 80%, 18 tests, live run clean.
- Step 4: cut parked code (about 4,000 lines), 17 tests pass. config.py down to 15 lines, deps from 8 to 4.

## 10/12/2026
- Step 3: scraper rewritten (src/scraper.py, src/listings_db.py), 16 tests, live run twice. Live run found a bug fixtures missed: promoted listings repeat across pages.
- Step 2: src/listing_parser.py plus 5 saved ESPC pages in tests/fixtures, 4 parser tests. Garden flag changed to 1/NULL after finding 0 was a false "no".

## 09/12/2026
- Schema v2: fact columns, postcode, lat/lon, listing_distances. Area counts skipped (Overpass blocked).
- Added `src/schema.sql` (listings + listing_snapshots), tested in isolation. Nothing uses it yet.
- Reviewed repo, baseline 30 tests pass, wrote the reset plan (ESPC only, DB first).
- Over-complicated: five layers (scoring, alerts, bot, PDFs, finance) built before the listing data was settled.
