from src.llm_parser import parse_deterministic_regex, parse_home_report_data


def test_parse_deterministic_regex_success():
    sample_text = """
    SINGLE SURVEY VALUATION
    Market Value £215,000
    Property Address: 42 Leith Walk, Edinburgh
    Energy Performance Certificate Current Rating Band C
    Gross internal floor area: 68 m²
    Date of Inspection: 14 May 2026
    Council Tax Band C
    Double glazing
    Gas central heating
    """
    res = parse_deterministic_regex(sample_text)
    assert res["valuation"] == 215000
    assert res["epc_rating"] == "C"
    assert res["floor_area_m2"] == 68.0
    assert res["report_date"] == "14 May 2026"
    assert res["council_tax_band"] == "C"
    assert res["glazing_type"] == "double"
    assert res["heating_type"] == "gas_central"
    assert res["confidence"] == "HIGH"


def test_parse_deterministic_regex_fallback():
    sample_text = "General property description with no explicit valuation string."
    res = parse_deterministic_regex(sample_text, listing_price_fallback=180000)
    assert res["valuation"] == 180000
    assert res["floor_area_m2"] is None
    assert res["report_date"] == ""
    assert res["confidence"] == "MEDIUM"


def test_parse_home_report_data_flow():
    sample_text = "SINGLE SURVEY VALUATION Market Value £225,000 Energy Rating: Band B Gross internal floor area: 85 m² Date of Report: 20 May 2026 Council Tax Band D"
    res = parse_home_report_data(sample_text)
    assert res["valuation"] == 225000
    assert res["epc_rating"] == "B"
    assert res["floor_area_m2"] == 85.0
    assert res["report_date"] == "20 May 2026"
    assert res["council_tax_band"] == "D"
    assert res["valuation_source"] == "home_report_regex"
    assert res["data_quality"] == "HIGH"
