import pytest
from pathlib import Path
from src.db import (
    init_db,
    hash_url,
    get_connection,
    save_or_update_property,
    save_home_report,
    save_financial_evaluation,
    save_preference_evaluation,
    get_unnotified_candidates
)


@pytest.fixture
def temp_db(tmp_path):
    db_file = tmp_path / "test_v2_2_properties.db"
    init_db(db_file)
    return db_file


def test_v2_2_multi_table_db_workflow(temp_db):
    url = "https://espc.com/property/test-flat-marchmont/555"
    u_hash = hash_url(url)

    # 1. Save Property into properties table (Initial price £195,000)
    res1 = save_or_update_property({
        "url_hash": u_hash,
        "url": url,
        "title": "2 Bed Marchmont Flat",
        "address": "15 Marchmont Rd",
        "listing_price": 195000,
        "listing_price_text": "Offers Over £195,000",
        "price_type": "offers_over",
        "bedrooms": 2,
        "property_type": "flat",
        "floor_area_m2": 72.5
    }, db_path=temp_db)

    assert res1["is_new"] is True
    prop_id = res1["property_id"]

    # 2. Update Property with Price Drop to £190,000
    res2 = save_or_update_property({
        "url_hash": u_hash,
        "url": url,
        "title": "2 Bed Marchmont Flat",
        "address": "15 Marchmont Rd",
        "listing_price": 190000,
        "listing_price_text": "Offers Over £190,000",
        "price_type": "offers_over",
        "bedrooms": 2,
        "property_type": "flat"
    }, db_path=temp_db)

    assert res2["is_new"] is False
    assert res2["price_dropped"] is True
    assert res2["old_price"] == 195000

    # Verify price_history table entries (Should have 2 records!)
    conn = get_connection(temp_db)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM price_history WHERE property_id = ? ORDER BY id ASC", (prop_id,))
    history = cursor.fetchall()
    conn.close()

    assert len(history) == 2
    assert history[0]["price"] == 195000
    assert history[1]["price"] == 190000

    # 3. Save Home Report into home_reports table
    hr_id = save_home_report({
        "property_id": prop_id,
        "report_url": "https://espc.com/downloads/schedule/555_espc",
        "report_date": "14 May 2026",
        "valuation": 195000,
        "epc_rating": "C",
        "floor_area_m2": 72.5,
        "valuation_source": "regex"
    }, db_path=temp_db)
    assert hr_id > 0

    # 4. Save Preference Evaluation
    pe_id = save_preference_evaluation({
        "property_id": prop_id,
        "hard_pref_match": "MATCH",
        "disqualification_reasons": "",
        "preference_score": 85.0
    }, db_path=temp_db)
    assert pe_id > 0

    # 5. Save Financial Evaluation with Home Report Link & Snapshots
    eval_id = save_financial_evaluation({
        "property_id": prop_id,
        "home_report_id": hr_id,
        "estimated_offer": 204750.0,
        "mortgage_amount": 185250.0,
        "mortgage_ltv": 0.95,
        "cash_required": 21395.0,
        "lbtt": 95.0,
        "legal_fee": 1800.0,
        "valuation_to_listing_ratio": 1.0263,
        "offer_to_valuation_ratio": 1.05,
        "price_per_m2": 2824.14,
        "valuation_per_m2": 2689.66,
        "affordability_state": "NEAR_LIMIT",
        "data_quality": "HIGH",
        "offer_premium_percent": 5.0,
        "ltv_limit": 0.95,
        "cash_ceiling": 21000.0
    }, db_path=temp_db)
    assert eval_id > 0

    from src.db import save_property_evaluation
    save_property_evaluation({
        "property_id": prop_id,
        "home_report_id": hr_id,
        "financial_evaluation_id": eval_id,
        "preference_evaluation_id": pe_id,
        "quality_score": 75.0,
        "overall_score": 65.0,
        "score_breakdown": '{"price_value": 15}'
    }, db_path=temp_db)

    # 6. Unnotified candidate check
    candidates = get_unnotified_candidates("new_candidate", db_path=temp_db)
    assert len(candidates) == 1


def test_stage_2_db_query_apis(temp_db):
    from src.db import (
        get_system_stats,
        get_top_candidates,
        get_new_listings,
        get_property_details,
        search_properties,
        get_market_stats,
        save_or_update_property,
        save_home_report,
        save_financial_evaluation,
        save_preference_evaluation,
        save_property_evaluation
    )

    prop = save_or_update_property({
        "url_hash": "test123hash",
        "url": "https://espc.com/property/123",
        "title": "3 Bed Morningside Villa",
        "address": "12 Morningside Road",
        "listing_price": 350000,
        "listing_price_text": "Offers Over £350,000",
        "price_type": "offers_over",
        "bedrooms": 3,
        "property_type": "flat",
        "floor_area_m2": 95.0,
        "council_tax_band": "D"
    }, db_path=temp_db)
    pid = prop["property_id"]

    hr_id = save_home_report({
        "property_id": pid,
        "report_url": "https://espc.com/hr/123",
        "report_date": "20 May 2026",
        "valuation": 360000,
        "epc_rating": "B",
        "floor_area_m2": 95.0,
        "valuation_source": "home_report_regex"
    }, db_path=temp_db)

    pref_id = save_preference_evaluation({
        "property_id": pid,
        "hard_pref_match": "MATCH",
        "preference_score": 90.0
    }, db_path=temp_db)

    fin_id = save_financial_evaluation({
        "property_id": pid,
        "home_report_id": hr_id,
        "estimated_offer": 360000.0,
        "mortgage_amount": 342000.0,
        "mortgage_ltv": 0.95,
        "cash_required": 19800.0,
        "price_per_m2": 3684.21,
        "affordability_state": "AFFORDABLE",
        "financial_score": 85.0
    }, db_path=temp_db)

    save_property_evaluation({
        "property_id": pid,
        "home_report_id": hr_id,
        "financial_evaluation_id": fin_id,
        "preference_evaluation_id": pref_id,
        "quality_score": 88.0,
        "overall_score": 87.5
    }, db_path=temp_db)

    stats = get_system_stats(temp_db)
    assert stats["total_properties"] == 1
    assert stats["active_properties"] == 1
    assert stats["affordable_count"] == 1

    top = get_top_candidates(limit=5, db_path=temp_db)
    assert len(top) == 1
    assert top[0]["property_id"] == pid

    newListings = get_new_listings(limit=5, db_path=temp_db)
    assert len(newListings) == 1

    details = get_property_details(pid, db_path=temp_db)
    assert details is not None
    assert details["title"] == "3 Bed Morningside Villa"

    search_res = search_properties("Morningside", limit=5, db_path=temp_db)
    assert len(search_res) == 1

    mkt = get_market_stats(temp_db)
    assert mkt["avg_asking_price"] == 350000.0
