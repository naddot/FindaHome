import pytest
from src.financial_engine import (
    calculate_ftb_lbtt,
    calculate_estimated_mortgage_payment,
    evaluate_financial_model
)


def test_ftb_lbtt_exact_discontinuity_boundaries():
    # Exact boundary discontinuities for Scottish First Time Buyer LBTT
    assert calculate_ftb_lbtt(199999.0) == 0.0
    assert calculate_ftb_lbtt(200000.0) == 0.0
    assert calculate_ftb_lbtt(200001.0) == 0.02
    assert calculate_ftb_lbtt(249999.0) == 999.98
    assert calculate_ftb_lbtt(250000.0) == 1000.0
    assert calculate_ftb_lbtt(250001.0) == 1000.05


def test_evaluate_financial_model_v2_2_snapshots_and_m2():
    # HR Valuation = £190,000, Listing Price = £185,000, Floor Area = 70.0 m²
    # Estimated Offer (HR+5%) = £199,500
    # Mortgage (95% HR) = £180,500
    # Cash to Purchase = £19,000
    # LBTT on £199,500 = £0.00
    # Legal Fee = £1,800.00
    # Total Cash Required = £20,800.00 (<= £21,000) -> AFFORDABLE
    # Valuation Premium: £190k vs £185k = +2.7%
    res = evaluate_financial_model(190000, listing_price=185000, floor_area_m2=70.0)
    assert res["estimated_offer"] == 199500.0
    assert res["mortgage_amount"] == 180500.0
    assert res["mortgage_ltv"] == 0.95
    assert res["cash_to_purchase"] == 19000.0
    assert res["lbtt"] == 0.0
    assert res["cash_required"] == 20800.0
    assert res["affordability_state"] == "AFFORDABLE"
    assert res["valuation_premium_percent"] == 2.7
    assert res["price_per_m2"] == 2850.0
    assert res["valuation_per_m2"] == 2714.29
    assert res["offer_premium_percent"] == 5.0
    assert res["cash_ceiling"] == 21000.0


def test_evaluate_financial_model_strict_boundary_semantics():
    # HR = £191,800 -> Est Offer = £201,390 -> Mortgage = £182,210 -> Cash to Purchase = £19,180
    # LBTT on £201,390 = (£1,390 * 0.02) = £27.80
    # Legal = £1,800 -> Total Cash = £19,180 + £27.80 + £1,800 = £21,007.80 (> £21k) -> NEAR_LIMIT
    res_near = evaluate_financial_model(191800)
    assert res_near["cash_to_purchase"] == 19180.0
    assert res_near["cash_required"] > 21000.0
    assert res_near["affordability_state"] == "NEAR_LIMIT"
