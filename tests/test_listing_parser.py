from pathlib import Path

import pytest

from src.listing_parser import parse_listing_page

FIXTURES = Path(__file__).parent / "fixtures"


def parse(n):
    return parse_listing_page((FIXTURES / f"listing_{n}.html").read_text(errors="ignore"))


def test_full_listing():
    d = parse(5)
    assert d["address"] == "12 (flat 4), James Street, Portobello, Edinburgh, EH15 2DT"
    assert (d["postcode"], d["postcode_district"]) == ("EH15 2DT", "EH15")
    assert (d["bedrooms"], d["bathrooms"], d["floor_area_m2"]) == (2, 1, 88.0)
    assert (d["property_type"], d["floor_level"]) == ("flat", "second")
    assert (d["epc_rating"], d["council_tax_band"], d["tenure"]) == ("C", "D", "Freehold")
    assert (d["price"], d["price_type"]) == (290000, "offers_over")


def test_missing_floor_area_is_none():
    d = parse(2)  # new build with no floor area on the page
    assert d["floor_area_m2"] is None
    assert (d["property_type"], d["price"], d["price_type"]) == ("house", 399995, "fixed_price")


def test_basement_and_garden():
    assert parse(3)["floor_level"] == "basement"
    assert parse(4)["has_garden"] == 1
    assert parse(1)["has_garden"] is None  # "Dean Garden membership" is not a garden


def test_not_a_listing_raises():
    with pytest.raises(ValueError):
        parse_listing_page("<html><body>Page not found</body></html>")
