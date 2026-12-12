"""Turn one ESPC listing page into a dict shaped like the `listings` and `listing_snapshots` columns.

Missing facts are None, never a guess. A page with no <h1> is not a listing and raises.
"""
import re

from bs4 import BeautifulSoup

PRICE = re.compile(r"(Offers over|Fixed price|Offers around|Offers in the region of|Guide price|Offers invited)\s*£\s*([\d,]+)", re.I)
PRICE_TYPES = {"offers over": "offers_over", "fixed price": "fixed_price", "offers around": "offers_around"}
POSTCODE = re.compile(r"\b([A-Z]{1,2}\d{1,2}[A-Z]?)\s*(\d[A-Z]{2})\b")
TENURES = r"Freehold|Leasehold|Feudal|Share of freehold|Shared ownership"
PROPERTY_TYPES = {
    "studio": "studio", "maisonette": "maisonette", "bungalow": "bungalow",
    "flat": "flat", "apartment": "flat",
    "house": "house", "townhouse": "house", "villa": "house", "cottage": "house", "terraced": "house",
}
FLOORS = {"basement": "basement", "ground": "ground", "first": "first", "second": "second", "third": "third",
          "fourth": "fourth_plus", "fifth": "fourth_plus", "top": "fourth_plus"}


def parse_price(text: str):
    """Return (price, price_text, price_type), all None when no price is shown."""
    m = PRICE.search(text)
    if not m:
        return None, None, None
    return int(m.group(2).replace(",", "")), m.group(0), PRICE_TYPES.get(m.group(1).lower())


def _first(pattern: str, text: str):
    m = re.search(pattern, text, re.I)
    return m.group(1) if m else None


def _int(value):
    return int(value) if value is not None else None


def parse_listing_page(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    h1 = soup.find("h1")
    if h1 is None:
        raise ValueError("no <h1>: not an ESPC listing page")
    title = h1.get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))

    address_el = h1.find_next(string=POSTCODE)
    address = re.sub(r"\s+", " ", address_el).strip() if address_el else None
    postcode = None
    if address and (m := POSTCODE.search(address)):
        postcode = f"{m.group(1)} {m.group(2)}"

    price, price_text, price_type = parse_price(text)
    title_words = title.lower().split()
    # "double upper flat": the floor word is rarely there, "upper"/"lower" are ambiguous so they stay None.
    floor_level = next((FLOORS[w] for w in title_words if w in FLOORS), None)
    property_type = next((PROPERTY_TYPES[w] for w in title_words if w in PROPERTY_TYPES), None)

    # Features block: "Key features ..." or "Property highlight: ..." up to the description.
    features_m = re.search(r"(?:Key features|Property highlight:?)(.*?)Property description", text)
    features = features_m.group(1).strip() if features_m else None
    area_m2 = _first(r"ft² / (\d+)\s*m²", text)

    return {
        "address": address,
        "postcode": postcode,
        "postcode_district": postcode.split()[0] if postcode else None,
        "bedrooms": 0 if property_type == "studio" else _int(_first(r"(\d+) bedrooms?", text)),
        "bathrooms": _int(_first(r"(\d+) bathrooms?", text)),
        "property_type": property_type,
        "floor_level": floor_level,
        "floor_area_m2": float(area_m2) if area_m2 else None,
        "epc_rating": (_first(r"EPC rating ([A-G])\b", text) or "").upper() or None,
        "council_tax_band": (_first(r"Council tax band ([A-H])\b", text) or "").upper() or None,
        "tenure": _first(rf"Council tax band [A-H] ({TENURES})", text),
        # 1 or None only: not being listed in the features does not prove there is no garden.
        # shortcut: features text only, so a garden mentioned just in the description is missed. Check against real data later.
        "has_garden": 1 if features and re.search(r"garden(?! membership)", features, re.I) else None,
        "has_balcony": 1 if features and "balcony" in features.lower() else None,
        "key_features": features,
        "price": price,
        "price_text": price_text,
        "price_type": price_type,
    }
