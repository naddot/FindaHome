import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent.resolve()
load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

LISTINGS_DB_PATH = BASE_DIR / "listings.db"

ESPC_SEARCH_URL = os.getenv("ESPC_SEARCH_URL", "https://espc.com/properties?locations=edinburgh")
MAX_PAGES_TO_SCRAPE = int(os.getenv("MAX_PAGES_TO_SCRAPE", "3"))
REQUEST_TIMEOUT = 15
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
)
