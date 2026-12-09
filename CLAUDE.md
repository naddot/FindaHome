# FindaHome

Scrapes ESPC (Edinburgh only) into a SQLite database of property listings. Everything else (scoring, alerts, Home Report parsing) is parked until the data is good.

## Run
- Venv: `venv/` (systemd units point at it). `venv/bin/python -m pytest -q` runs the tests.
- Scrape: `venv/bin/python -m src.main`. Search URL and page cap come from `.env` (`ESPC_SEARCH_URL`, `MAX_PAGES_TO_SCRAPE`).
- Database: `properties.db` at the repo root (git-ignored).

## Gotchas
- Branch rule: never commit to `main`.
- `systemd/` units are live on the user's machine. Do not change them without asking.
- Secrets live in `.env` only.
