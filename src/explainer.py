from typing import Dict, Any, List, Optional
import sqlite3
from src.db import get_property_details, search_properties
from src.scoring import canonicalize_neighborhood, score_property
from src.preference_engine import evaluate_pre_hr_hard_preferences, evaluate_post_hr_hard_preferences
from config import MAX_PURCHASE_CASH, MIN_FLOOR_AREA_M2, MIN_BEDROOMS, MAX_COUNCIL_TAX_BAND


def generate_why_interesting(details: Dict[str, Any]) -> List[str]:
    """Generate human-readable positive highlights explaining why a property is attractive."""
    why = []

    # 1. Valuation relationship
    listing_price = details.get("listing_price") or 0
    hr_val = details.get("hr_valuation") or 0
    val_premium = details.get("valuation_premium_percent")
    val_ratio = details.get("valuation_to_listing_ratio")

    if hr_val > 0 and listing_price > 0:
        diff = hr_val - listing_price
        if diff > 0:
            why.append(f"£{diff:,} below Home Report valuation (+{val_premium:.1f}% vs listing)")
        elif diff == 0:
            why.append("Listed at exact Home Report valuation")

    # 2. Floor space
    area = details.get("floor_area_m2")
    beds = details.get("bedrooms")
    if area:
        if beds == 2 and area >= 70.0:
            why.append(f"Unusually spacious for a 2-bed ({area}m²)")
        elif beds == 1 and area >= 55.0:
            why.append(f"Generous floor space for a 1-bed ({area}m²)")
        elif area >= 80.0:
            why.append(f"Large floor space ({area}m²)")

    # 3. Financial Affordability
    cash_req = details.get("cash_required") or 0.0
    aff = details.get("affordability_state", "UNKNOWN")
    if aff == "AFFORDABLE" and cash_req > 0:
        margin = MAX_PURCHASE_CASH - cash_req
        if margin >= 2000:
            why.append(f"Fully affordable (£{cash_req:,.2f} cash required, £{margin:,.2f} under ceiling)")
        else:
            why.append(f"Affordable cash requirement (£{cash_req:,.2f} total cash)")

    # 4. Aspect / Orientation
    aspect = (details.get("aspect") or "").lower()
    if aspect in ("south", "south_west"):
        why.append("South / South-West facing aspect (maximum natural light)")
    elif aspect == "west":
        why.append("West-facing aspect (evening light)")

    # 5. Outdoor space / Garden
    garden = (details.get("garden_type") or "").lower()
    if garden == "private":
        why.append("Private garden included")
    elif garden == "shared":
        why.append("Shared garden access")
    elif garden == "balcony":
        why.append("Balcony / terrace included")

    # 6. Preferred Neighborhood
    canonical_area = details.get("neighborhood_canonical") or ""
    if canonical_area and canonical_area != "unknown":
        why.append(f"Located in preferred neighborhood: {canonical_area.title()}")

    # 7. Energy Efficiency & Heating
    epc = (details.get("epc_rating") or "").upper()
    if epc in ("A", "B"):
        why.append(f"High energy efficiency (EPC Band {epc})")

    glazing = (details.get("glazing_type") or "").lower()
    if glazing == "double":
        why.append("Double glazing throughout")

    return why


def generate_concerns(details: Dict[str, Any]) -> List[str]:
    """Generate human-readable concerns or caveats for a property."""
    concerns = []

    # 1. Financial Concerns
    cash_req = details.get("cash_required") or 0.0
    aff = details.get("affordability_state", "UNKNOWN")
    if aff == "UNAFFORDABLE":
        over = cash_req - MAX_PURCHASE_CASH
        concerns.append(f"Total cash required (£{cash_req:,.2f}) exceeds £21,000 ceiling by £{over:,.2f}")
    elif aff == "NEAR_LIMIT":
        concerns.append(f"Near cash ceiling (£{cash_req:,.2f} cash required)")

    # 2. Floor Level / Ground Floor
    floor_level = (details.get("floor_level") or "").lower()
    garden = (details.get("garden_type") or "").lower()
    if floor_level in ("ground", "lower_ground"):
        if garden not in ("private", "shared"):
            concerns.append("Ground floor flat without garden access")

    # 3. Energy Rating
    epc = (details.get("epc_rating") or "").upper()
    if epc in ("D", "E", "F"):
        concerns.append(f"Lower EPC rating (Band {epc}) — potential heating cost implications")

    # 4. Price per m²
    price_m2 = details.get("price_per_m2")
    if price_m2 and price_m2 > 3500.0:
        concerns.append(f"Higher price per m² (£{price_m2:,.2f}/m²)")

    # 5. Council Tax
    tax_band = (details.get("council_tax_band") or "").upper()
    if tax_band in ("E", "F", "G", "H"):
        concerns.append(f"High Council Tax Band ({tax_band})")

    return concerns


def explain_property(target: str, db_path=None) -> Optional[Dict[str, Any]]:
    """
    Produce a full human-friendly explainability breakdown for a property specified by ID or keyword.
    """
    row = None
    if str(target).isdigit():
        row = get_property_details(int(target), db_path=db_path)

    if not row:
        matches = search_properties(str(target), limit=1, db_path=db_path)
        if matches:
            row = get_property_details(matches[0]["property_id"], db_path=db_path)

    if not row:
        return None

    details = dict(row)
    prop_id = details["property_id"]

    # Re-evaluate hard preferences to get explicit component status
    post_status, post_reasons, post_missing = evaluate_post_hr_hard_preferences(details, details)

    # Score breakdown
    hr_dict = {
        "valuation": details.get("hr_valuation", 0),
        "epc_rating": details.get("epc_rating", "Unknown"),
        "floor_area_m2": details.get("floor_area_m2"),
        "garden_type": details.get("garden_type", "unknown"),
        "glazing_type": details.get("glazing_type", "unknown"),
        "aspect": details.get("aspect", "unknown"),
        "heating_type": details.get("heating_type", "unknown")
    }

    fin_dict = {
        "affordability_state": details.get("affordability_state", "UNKNOWN"),
        "cash_required": details.get("cash_required", 0.0),
        "valuation_to_listing_ratio": details.get("valuation_to_listing_ratio"),
        "valuation_premium_percent": details.get("valuation_premium_percent"),
        "price_per_m2": details.get("price_per_m2"),
        "floor_area_m2": details.get("floor_area_m2")
    }

    score_res = score_property(details, hr_dict, fin_dict)

    why_interesting = generate_why_interesting(details)
    concerns = generate_concerns(details)

    return {
        "details": details,
        "hard_preferences": {
            "status": post_status,
            "reasons": post_reasons,
            "missing_fields": post_missing,
            "checks": {
                "bedrooms": f"{details.get('bedrooms')} >= {MIN_BEDROOMS}",
                "floor_area": f"{details.get('floor_area_m2')}m² >= {MIN_FLOOR_AREA_M2}m²" if details.get('floor_area_m2') else "Missing",
                "council_tax": f"Band {details.get('council_tax_band', 'Unknown').upper()} <= Band {MAX_COUNCIL_TAX_BAND}"
            }
        },
        "financial_summary": {
            "listing_price": details.get("listing_price"),
            "hr_valuation": details.get("hr_valuation"),
            "estimated_offer": details.get("estimated_offer"),
            "mortgage_amount": details.get("mortgage_amount"),
            "cash_to_purchase": details.get("cash_to_purchase"),
            "lbtt": details.get("lbtt"),
            "legal_fee": details.get("legal_fee"),
            "cash_required": details.get("cash_required"),
            "affordability_state": details.get("affordability_state")
        },
        "scores": score_res,
        "why_interesting": why_interesting,
        "concerns": concerns
    }
