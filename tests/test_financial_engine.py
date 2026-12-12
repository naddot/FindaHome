from src.financial_engine import calculate_ftb_lbtt


def test_ftb_lbtt_exact_discontinuity_boundaries():
    assert calculate_ftb_lbtt(199999.0) == 0.0
    assert calculate_ftb_lbtt(200000.0) == 0.0
    assert calculate_ftb_lbtt(200001.0) == 0.02
    assert calculate_ftb_lbtt(249999.0) == 999.98
    assert calculate_ftb_lbtt(250000.0) == 1000.0
    assert calculate_ftb_lbtt(250001.0) == 1000.05
