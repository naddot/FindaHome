# FindaHome

Scrapes ESPC (Edinburgh only) into a local SQLite database, `listings.db`: one row per listing, plus a price snapshot every run so price changes show up.

## Run
```bash
python -m venv venv && venv/bin/python -m pip install -r requirements.txt
venv/bin/python -m src.scraper        # scrape
venv/bin/python -m pytest -q          # tests, no network
```

Schema: `src/schema.sql`. Parked ideas (alerts, scoring, Home Report PDFs) are in git history on `main`.
