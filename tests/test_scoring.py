from src.scoring import score_property, calculate_financial_score, calculate_quality_score, calculate_preference_score


def test_calculate_financial_score_continuity():
    # 1. cash <= 18000 -> 100.0
    assert calculate_financial_score({"cash_required": 17500.0}) == 100.0

    # 2. 18000 < cash <= 21000 -> 80.0 to 100.0
    assert calculate_financial_score({"cash_required": 19500.0}) == 90.0
    assert calculate_financial_score({"cash_required": 21000.0}) == 80.0

    # 3. 21000 < cash <= 23000 (NEAR_LIMIT) -> 50.0 to 80.0
    # cash = 22000 -> 50 + 30 * (1000 / 2000) = 65.0
    assert calculate_financial_score({"cash_required": 22000.0}) == 65.0
    assert calculate_financial_score({"cash_required": 23000.0}) == 50.0

    # 4. Smooth continuous transition above £23,000 without 1p step drop!
    score_23000 = calculate_financial_score({"cash_required": 23000.0})
    score_23001 = calculate_financial_score({"cash_required": 23001.0})
    assert score_23000 == 50.0
    assert score_23001 == 50.0  # Smooth continuous transition
    assert calculate_financial_score({"cash_required": 25000.0}) == 46.0
    assert calculate_financial_score({"cash_required": 30000.0}) == 38.3


def test_calculate_quality_score_known_properties():
    # Property A: Top tier quality
    prop_a = {"floor_area_m2": 80.0}
    hr_a = {"epc_rating": "A", "floor_area_m2": 80.0}
    fin_a = {"valuation_to_listing_ratio": 1.06, "price_per_m2": 2400.0}
    assert calculate_quality_score(prop_a, hr_a, fin_a) == 100.0

    # Property B: Lower quality
    prop_b = {"floor_area_m2": 45.0}
    hr_b = {"epc_rating": "E", "floor_area_m2": 45.0}
    fin_b = {"valuation_to_listing_ratio": 0.94, "price_per_m2": 3600.0}
    # EPC E (40*0.25=10), Val ratio 0.94 (50*0.35=17.5), price_m2 3600 (50*0.25=12.5), space 45 (50*0.15=7.5) -> Total = 47.5
    assert calculate_quality_score(prop_b, hr_b, fin_b) == 47.5


def test_calculate_quality_score_missing_floor_area_renormalization():
    # Missing floor area -> exclude price_per_m2 (0.25) and space (0.15). Total remaining weights: EPC (0.25) + Val Ratio (0.35) = 0.60
    prop = {"floor_area_m2": None}
    hr = {"epc_rating": "B", "floor_area_m2": None}  # B = 90.0
    fin = {"valuation_to_listing_ratio": 1.05}        # 1.05 = 100.0

    # Renormalized: 90.0 * (0.25 / 0.60) + 100.0 * (0.35 / 0.60) = 37.5 + 58.333 = 95.833 -> 95.8
    score = calculate_quality_score(prop, hr, fin)
    assert score == 95.8


def test_overall_score_weighting_exact():
    # Verify exact overall score weights: 50% Financial + 25% Quality + 25% Preference
    # If Financial = 80, Quality = 70, Preference = 90
    # Expected overall = 0.50 * 80 + 0.25 * 70 + 0.25 * 90 = 40 + 17.5 + 22.5 = 80.0
    prop = {
        "title": "2 bed flat in Marchmont",
        "address": "42 Marchmont Place, Edinburgh",
        "listing_price": 180000
    }
    hr = {
        "valuation": 190000,
        "epc_rating": "C",         # 75
        "floor_area_m2": 68.0,     # 85
        "garden_type": "private",  # +15 pts
        "aspect": "south",         # +10 pts
        "glazing_type": "double",  # +8 pts
        "heating_type": "gas_central" # +5 pts
    }
    fin = {
        "affordability_state": "AFFORDABLE",
        "cash_required": 21000.0,  # Financial score = 80.0
        "valuation_to_listing_ratio": 1.055, # Quality score calculation
        "price_per_m2": 2800.0
    }

    res = score_property(prop, hr, fin)
    assert res["financial_score"] == 80.0
    # Overall score must equal 0.5*Fin + 0.25*Qual + 0.25*Pref
    expected = round((res["financial_score"] * 0.5) + (res["quality_score"] * 0.25) + (res["preference_score"] * 0.25), 1)
    assert res["overall_score"] == expected
