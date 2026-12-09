# HISTORY
- Added `src/schema.sql` (listings + listing_snapshots), tested in isolation. Nothing uses it yet.

## 09/12/2026
- Reviewed repo, baseline 30 tests pass, wrote the reset plan (ESPC only, DB first).
- Over-complicated: five layers (scoring, alerts, bot, PDFs, finance) built before the listing data was settled.
