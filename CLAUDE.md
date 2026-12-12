# FindaHome

Scrapes ESPC (Edinburgh only) into a SQLite database of property listings. Everything else (scoring, alerts, Home Report parsing) is parked until the data is good.

## Run
- Venv: `venv/`. `venv/bin/python -m pytest -q` runs the tests.
- Scrape: `venv/bin/python -m src.scraper`. Search URL and page cap come from `.env` (`ESPC_SEARCH_URL`, `MAX_PAGES_TO_SCRAPE`).
- Distances: copy `config/places.example.yaml` to `config/places.yaml` (git-ignored, personal postcodes), then `venv/bin/python -m src.places`.
- Database: `listings.db` at the repo root (git-ignored). Schema in `src/schema.sql`.

## Gotchas
- Branch rule: never commit to `main`.
- No scheduler yet. The old systemd units were deleted (they were never installed).
- Secrets live in `.env` only.
