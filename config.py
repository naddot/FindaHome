import os
import json
import hashlib
import yaml
from pathlib import Path
from dotenv import load_dotenv

# Base Directory Setup
BASE_DIR = Path(__file__).parent.resolve()
env_path = BASE_DIR / ".env"
load_dotenv(dotenv_path=env_path, override=True)

DB_PATH = BASE_DIR / "properties.db"
LISTINGS_DB_PATH = BASE_DIR / "listings.db"
TEMP_DIR = BASE_DIR / "temp_pdfs"
PREFERENCES_YAML_PATH = BASE_DIR / "config" / "preferences.yaml"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

# Scraper Settings
ESPC_SEARCH_URL = os.getenv("ESPC_SEARCH_URL", "https://espc.com/properties?locations=edinburgh")
MAX_PAGES_TO_SCRAPE = int(os.getenv("MAX_PAGES_TO_SCRAPE", "3"))
REQUEST_TIMEOUT = 15
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# API Credentials
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")


# Load Preferences from config/preferences.yaml with Fallbacks
def load_user_preferences() -> dict:
    raw_data = {}
    if PREFERENCES_YAML_PATH.exists():
        try:
            with open(PREFERENCES_YAML_PATH, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
                if isinstance(loaded, dict):
                    raw_data = loaded
        except Exception as e:
            print(f"[Config] Warning: Failed to parse preferences.yaml: {e}")

    # Check if using the Human-Friendly House-Hunting Brief format
    if "property" in raw_data or "dealbreakers" in raw_data or "preferences" in raw_data:
        prop = raw_data.get("property", {})
        loc = raw_data.get("location", {})
        db = raw_data.get("dealbreakers", {})
        pref = raw_data.get("preferences", {})
        budget = raw_data.get("budget", {})

        hard_prefs = {
            "min_bedrooms": prop.get("minimum_bedrooms", 2),
            "max_council_tax_band": db.get("maximum_council_tax_band", "D"),
            "min_floor_area_m2": prop.get("minimum_floor_area_m2", 45.0),
            "require_garden_for_ground_floor": db.get("ground_floor_requires_garden", True),
            "garden_required_floor_levels": db.get("garden_required_floor_levels", ["ground", "lower_ground"]),
            "excluded_property_types": prop.get("excluded_types", ["studio"])
        }

        soft_prefs = {
            "weights": {
                "private_garden": pref.get("private_garden", 15),
                "shared_garden": pref.get("shared_garden", 8),
                "balcony": pref.get("balcony", 10),
                "south_aspect": pref.get("south_facing", 10),
                "west_aspect": pref.get("west_facing", 6),
                "double_glazing": pref.get("double_glazing", 8),
                "gas_heating": pref.get("gas_heating", 5),
                "preferred_area": pref.get("preferred_neighborhood", 12)
            },
            "preferred_neighborhoods": loc.get("preferred_neighborhoods", [
                "marchmont", "bruntsfield", "trinity", "leith",
                "morningside", "stockbridge", "portobello", "duddingston", "carrick knowe"
            ])
        }

        budget_prefs = {
            "max_purchase_cash": budget.get("maximum_cash_required", 21000.0),
            "near_limit_buffer": budget.get("near_limit_buffer", 2000.0),
            "offer_premium_percent": budget.get("offer_premium_percent", 5.0),
            "mortgage_ltv": budget.get("mortgage_ltv", 0.95),
            "legal_fee": budget.get("legal_fee", 1800.0)
        }

        n_mapping = raw_data.get("neighborhood_mapping", {
            "leith walk": "leith",
            "newhaven": "leith",
            "comely bank": "stockbridge",
            "newington": "marchmont",
            "tollcross": "bruntsfield"
        })

        return {
            "hard_preferences": hard_prefs,
            "soft_preferences": soft_prefs,
            "budget": budget_prefs,
            "neighborhood_mapping": n_mapping
        }

    # Standard / Legacy Format Fallback
    hard_prefs = raw_data.get("hard_preferences", {
        "min_bedrooms": 2,
        "max_council_tax_band": "D",
        "min_floor_area_m2": 45.0,
        "require_garden_for_ground_floor": True,
        "garden_required_floor_levels": ["ground", "lower_ground"],
        "excluded_property_types": ["studio"]
    })

    soft_prefs = raw_data.get("soft_preferences", {
        "weights": {
            "private_garden": 15,
            "shared_garden": 8,
            "balcony": 10,
            "south_aspect": 10,
            "west_aspect": 6,
            "double_glazing": 8,
            "gas_heating": 5,
            "preferred_area": 12
        },
        "preferred_neighborhoods": [
            "marchmont", "bruntsfield", "trinity", "leith",
            "morningside", "stockbridge", "portobello", "duddingston", "carrick knowe"
        ]
    })

    budget_prefs = raw_data.get("budget", {
        "max_purchase_cash": float(os.getenv("MAX_PURCHASE_CASH", "21000.0")),
        "near_limit_buffer": float(os.getenv("NEAR_LIMIT_BUFFER", "2000.0")),
        "offer_premium_percent": float(os.getenv("OFFER_PREMIUM_PERCENT", "5.0")),
        "mortgage_ltv": float(os.getenv("DEFAULT_LTV_LIMIT", "0.95")),
        "legal_fee": float(os.getenv("LEGAL_FEE_ESTIMATE", "1800.0"))
    })

    n_mapping = raw_data.get("neighborhood_mapping") or raw_data.get("canonical_neighborhood_aliases", {
        "leith walk": "leith",
        "newhaven": "leith",
        "comely bank": "stockbridge",
        "newington": "marchmont",
        "tollcross": "bruntsfield"
    })

    return {
        "hard_preferences": hard_prefs,
        "soft_preferences": soft_prefs,
        "budget": budget_prefs,
        "neighborhood_mapping": n_mapping
    }


USER_PREFERENCES = load_user_preferences()

# Budget Constants (Overridden by preferences.yaml if present, else .env)
_budget_cfg = USER_PREFERENCES.get("budget", {})
MAX_PURCHASE_CASH = float(_budget_cfg.get("max_purchase_cash", os.getenv("MAX_PURCHASE_CASH", "21000.0")))
NEAR_LIMIT_BUFFER = float(_budget_cfg.get("near_limit_buffer", os.getenv("NEAR_LIMIT_BUFFER", "2000.0")))
LEGAL_FEE_ESTIMATE = float(_budget_cfg.get("legal_fee", os.getenv("LEGAL_FEE_ESTIMATE", "1800.0")))
OFFER_PREMIUM_PERCENT = float(_budget_cfg.get("offer_premium_percent", os.getenv("OFFER_PREMIUM_PERCENT", "5.0")))
DEFAULT_LTV_LIMIT = float(_budget_cfg.get("mortgage_ltv", os.getenv("DEFAULT_LTV_LIMIT", "0.95")))
MAX_LENDER_MORTGAGE = None

# Scottish First Time Buyer (FTB) LBTT Tax Brackets (Nil-rate band = £200,000)
FTB_LBTT_NIL_RATE = 200000.0
FTB_LBTT_BRACKETS = [
    (200000.0, 250000.0, 0.02),
    (250000.0, 325000.0, 0.05),
    (325000.0, 750000.0, 0.10),
    (750000.0, float("inf"), 0.12)
]

# Module-level Preference Variables & Weights
_hard = USER_PREFERENCES.get("hard_preferences", {})
_soft = USER_PREFERENCES.get("soft_preferences", {})
_weights = _soft.get("weights", {})

MIN_BEDROOMS = int(_hard.get("min_bedrooms", 2))
MAX_COUNCIL_TAX_BAND = str(_hard.get("max_council_tax_band", "D")).strip().upper()
MIN_FLOOR_AREA_M2 = float(_hard.get("min_floor_area_m2", 45.0))
REQUIRE_GARDEN_FOR_GROUND_FLOOR = bool(_hard.get("require_garden_for_ground_floor", True))
GARDEN_REQUIRED_FLOOR_LEVELS = [
    str(fl).strip().lower()
    for fl in _hard.get("garden_required_floor_levels", ["ground", "lower_ground"])
]

WEIGHT_PRIVATE_GARDEN = float(_weights.get("private_garden", 15.0))
WEIGHT_SHARED_GARDEN = float(_weights.get("shared_garden", 8.0))
WEIGHT_BALCONY = float(_weights.get("balcony", 10.0))
WEIGHT_SOUTH_ASPECT = float(_weights.get("south_aspect", 10.0))
WEIGHT_WEST_ASPECT = float(_weights.get("west_aspect", 6.0))
WEIGHT_DOUBLE_GLAZING = float(_weights.get("double_glazing", 8.0))
WEIGHT_GAS_HEATING = float(_weights.get("gas_heating", 5.0))
WEIGHT_PREFERRED_AREA = float(_weights.get("preferred_area", 12.0))

PREFERRED_NEIGHBORHOODS = [
    area.strip().lower()
    for area in _soft.get("preferred_neighborhoods", ["marchmont", "bruntsfield", "trinity", "leith", "morningside", "stockbridge", "portobello"])
]

_nm = USER_PREFERENCES.get("neighborhood_mapping") or USER_PREFERENCES.get("canonical_neighborhood_aliases", {})
NEIGHBORHOOD_MAPPING = {k.strip().lower(): v.strip().lower() for k, v in _nm.items()}

# Config Snapshots & Hashes
FINANCIAL_CONFIG_DICT = {
    "max_purchase_cash": MAX_PURCHASE_CASH,
    "near_limit_buffer": NEAR_LIMIT_BUFFER,
    "legal_fee_estimate": LEGAL_FEE_ESTIMATE,
    "offer_premium_percent": OFFER_PREMIUM_PERCENT,
    "default_ltv_limit": DEFAULT_LTV_LIMIT
}
FINANCIAL_CONFIG_SNAPSHOT = json.dumps(FINANCIAL_CONFIG_DICT, sort_keys=True)
FINANCIAL_CONFIG_HASH = hashlib.sha256(FINANCIAL_CONFIG_SNAPSHOT.encode("utf-8")).hexdigest()[:12]

PREFERENCE_CONFIG_SNAPSHOT = json.dumps({
    "hard_preferences": _hard,
    "soft_preferences": _soft
}, sort_keys=True)
PREFERENCE_CONFIG_HASH = hashlib.sha256(PREFERENCE_CONFIG_SNAPSHOT.encode("utf-8")).hexdigest()[:12]

SCORE_CONFIG_SNAPSHOT = json.dumps({
    "financial_weight": 0.50,
    "quality_weight": 0.25,
    "preference_weight": 0.25
}, sort_keys=True)
SCORE_CONFIG_HASH = hashlib.sha256(SCORE_CONFIG_SNAPSHOT.encode("utf-8")).hexdigest()[:12]
