import pytest
from src.preference_engine import evaluate_pre_hr_hard_preferences, evaluate_post_hr_hard_preferences


def test_evaluate_pre_hr_hard_preferences_matching():
    prop = {
        "title": "2 bed flat in Marchmont",
        "bedrooms": 2,
        "property_type": "flat"
    }
    status, disqual, missing = evaluate_pre_hr_hard_preferences(prop)
    assert status == "MATCH"
    assert len(disqual) == 0


def test_evaluate_pre_hr_hard_preferences_disqualified_studio():
    prop = {
        "title": "Studio flat in Leith",
        "bedrooms": 0,
        "property_type": "studio"
    }
    status, disqual, missing = evaluate_pre_hr_hard_preferences(prop)
    assert status == "DISQUALIFIED"
    assert any("studio" in d for d in disqual)


def test_evaluate_post_hr_hard_preferences_matching():
    prop = {
        "title": "2 bed first floor flat in Marchmont",
        "bedrooms": 2,
        "property_type": "flat",
        "floor_level": "first"
    }
    hr = {
        "valuation": 215000,
        "council_tax_band": "C",
        "floor_area_m2": 65.0,
        "garden_type": "shared"
    }
    status, disqual, missing = evaluate_post_hr_hard_preferences(prop, hr)
    assert status == "MATCH"
    assert len(disqual) == 0


def test_evaluate_post_hr_hard_preferences_disqualified_tax_band():
    prop = {
        "title": "2 bed flat in Morningside",
        "bedrooms": 2,
        "property_type": "flat"
    }
    hr = {
        "council_tax_band": "E",
        "floor_area_m2": 70.0
    }
    status, disqual, missing = evaluate_post_hr_hard_preferences(prop, hr)
    assert status == "DISQUALIFIED"
    assert any("Council Tax Band (E) exceeds maximum" in d for d in disqual)


def test_evaluate_post_hr_hard_preferences_insufficient_data():
    prop = {
        "title": "2 bed flat in Stockbridge",
        "bedrooms": 2,
        "property_type": "flat"
    }
    hr = {
        "council_tax_band": "unknown",
        "floor_area_m2": None
    }
    status, disqual, missing = evaluate_post_hr_hard_preferences(prop, hr)
    assert status == "INSUFFICIENT_DATA"
    assert any("Missing required property facts" in d for d in disqual)
    assert "council_tax_band" in missing
    assert "floor_area_m2" in missing
