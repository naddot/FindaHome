# HISTORY

## 09/12/2026
- Schema v2: fact columns, postcode, lat/lon, listing_distances. Area counts skipped (Overpass blocked).
- Added `src/schema.sql` (listings + listing_snapshots), tested in isolation. Nothing uses it yet.
- Reviewed repo, baseline 30 tests pass, wrote the reset plan (ESPC only, DB first).
- Over-complicated: five layers (scoring, alerts, bot, PDFs, finance) built before the listing data was settled.
