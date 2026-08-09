import pytest
import sqlite3
import yaml
from pathlib import Path
from src.db import init_db, cleanup_stale_listings, get_property_details, save_or_update_property
from src.explainer import explain_property, generate_why_interesting, generate_concerns
from config import load_user_preferences


def test_human_friendly_yaml_loader(tmp_path):
    yaml_content = """
property:
  minimum_bedrooms: 3
  minimum_floor_area_m2: 60.0
  excluded_types:
    - studio

location:
  preferred_neighborhoods:
    - leith
    - marchmont

dealbreakers:
  maximum_council_tax_band: E
  ground_floor_requires_garden: true

budget:
  maximum_cash_required: 25000.0

preferences:
  private_garden: 20
"""
    yaml_file = tmp_path / "preferences.yaml"
    yaml_file.write_text(yaml_content)

    # Backup & swap PREFERENCES_YAML_PATH
    import config
    orig_path = config.PREFERENCES_YAML_PATH
    config.PREFERENCES_YAML_PATH = yaml_file

    prefs = load_user_preferences()

    assert prefs["hard_preferences"]["min_bedrooms"] == 3
    assert prefs["hard_preferences"]["min_floor_area_m2"] == 60.0
    assert prefs["hard_preferences"]["max_council_tax_band"] == "E"
    assert prefs["budget"]["max_purchase_cash"] == 25000.0
    assert "leith" in prefs["soft_preferences"]["preferred_neighborhoods"]

    config.PREFERENCES_YAML_PATH = orig_path


def test_explainer_bullet_generation():
    details = {
        "property_id": 1,
        "listing_price": 220000,
        "hr_valuation": 230000,
        "valuation_premium_percent": 4.54,
        "floor_area_m2": 71.0,
        "bedrooms": 2,
        "cash_required": 19450.0,
        "affordability_state": "AFFORDABLE",
        "aspect": "south",
        "garden_type": "private",
        "neighborhood_canonical": "leith",
        "epc_rating": "B",
        "glazing_type": "double"
    }

    why = generate_why_interesting(details)
    assert any("below Home Report valuation" in item for item in why)
    assert any("Spacious" in item or "71m²" in item or "spacious" in item.lower() for item in why)
    assert any("South" in item for item in why)
    assert any("Leith" in item for item in why)

    concerns = generate_concerns(details)
    assert len(concerns) == 0


def test_stale_listings_cleanup(tmp_path):
    db_file = tmp_path / "test_stale.db"
    init_db(db_path=db_file)

    p1 = save_or_update_property({
        "url": "https://espc.com/stale1",
        "title": "Stale Flat",
        "listing_price": 200000
    }, db_path=db_file)

    p2 = save_or_update_property({
        "url": "https://espc.com/active1",
        "title": "Active Flat",
        "listing_price": 200000
    }, db_path=db_file)

    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE properties
        SET listing_last_seen = '2026-07-01 10:00:00'
        WHERE id = ?
    """, (p1["property_id"],))
    conn.commit()
    conn.close()

    cleaned = cleanup_stale_listings(days_threshold=7, db_path=db_file)
    assert cleaned == 1

    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("SELECT listing_status FROM properties WHERE id = ?", (p1["property_id"],))
    assert cursor.fetchone()[0] == "stale"
    cursor.execute("SELECT listing_status FROM properties WHERE id = ?", (p2["property_id"],))
    assert cursor.fetchone()[0] == "active"
    conn.close()
