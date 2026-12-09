# STATUS

Goal: a clean ESPC (Edinburgh only) listings database. No PDFs, no alerts, no scoring yet.
Branch: refactor/repo-sweep. Baseline: 30 tests pass on main.

## Milestones
1. [open] Schema: `listings` (one row per ESPC URL) + `listing_snapshots` (price, status, date, one row per run). Plain SQL.
2. [open] Scraper writes only to the new schema. Parse saved HTML in tests, no live calls.
3. [open] Cut parked code: bot, notifier, scoring, preferences, explainer, Gemini parser, financial engine, PDF extractor, their tests, config and deps.
4. [open] Trim README and docs to match. Delete the old `db.py` queries nobody calls.

## Now
Plan written. Waiting for review before any deletes (checkpoint after step 1 and before step 3).

## Next
Draft the schema in `docs/` or as SQL in `src/db.py`, show it, then build.

## Findings and decisions
- Decided: ESPC only, Edinburgh only, PDFs later, notifications later.
- `src/db.py` is 953 lines. Most of it serves the bot and scoring tables.
- Scraper fetches every detail page on every run, even for known listings.
- Scraper has a broad `except Exception` that hides failures, and it imports scoring for neighbourhood names.
- The `neighborhood_canonical` mapping lives in `scoring.py` and `config.py`. Keep only if we want area grouping.
- Parked code stays in git history on `main`.
