from src.scraper import clean_url, parse_price_details


def test_clean_url():
    url = "https://espc.com/property/34-3f1-strathearn-road-marchmont-eh9-2ab/36377682?cs=1&sid=707503&p=1"
    cleaned = clean_url(url)
    assert cleaned == "https://espc.com/property/34-3f1-strathearn-road-marchmont-eh9-2ab/36377682"


def test_parse_price_details():
    sample_text = "Offers Over £215,000"
    p_int, p_text, p_type = parse_price_details(sample_text)
    assert p_int == 215000
    assert p_text == "Offers Over £215,000"
    assert p_type == "offers_over"

    fixed_text = "Fixed Price £195,000 top floor flat"
    p_int2, p_text2, p_type2 = parse_price_details(fixed_text)
    assert p_int2 == 195000
    assert p_type2 == "fixed_price"
