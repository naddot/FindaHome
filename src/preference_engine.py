from typing import Dict, Any, Tuple, List, Optional
from config import USER_PREFERENCES, GARDEN_REQUIRED_FLOOR_LEVELS

# Council Tax Band map (A = 1, B = 2, C = 3, D = 4, E = 5, F = 6, G = 7, H = 8)
BAND_MAP = {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7, "H": 8}


def evaluate_pre_hr_hard_preferences(prop_dict: Dict[str, Any]) -> Tuple[str, List[str], List[str]]:
    """
    Stage 1: Pre-Home-Report cheap factual filters.
    Returns (status: 'MATCH' | 'DISQUALIFIED' | 'INSUFFICIENT_DATA', disqualification_reasons: List[str], missing_fields: List[str]).
    """
    hard_cfg = USER_PREFERENCES.get("hard_preferences", {})
    min_bedrooms = hard_cfg.get("min_bedrooms", 2)
    excluded_types = [t.lower() for t in hard_cfg.get("excluded_property_types", [])]

    reasons = []
    missing_fields = []

    # 1. Bedroom count check
    bedrooms = prop_dict.get("bedrooms")
    if bedrooms is None:
        missing_fields.append("bedrooms")
    elif bedrooms < min_bedrooms:
        reasons.append(f"Bedrooms ({bedrooms}) below minimum threshold ({min_bedrooms})")

    # 2. Excluded property types (e.g. studio)
    prop_type = (prop_dict.get("property_type") or "unknown").lower()
    if prop_type in excluded_types:
        reasons.append(f"Property type '{prop_type}' is in excluded property types list")

    if reasons:
        return "DISQUALIFIED", reasons, missing_fields

    if missing_fields:
        return "INSUFFICIENT_DATA", ["Bedroom count unknown prior to Home Report"], missing_fields

    return "MATCH", [], []


def evaluate_post_hr_hard_preferences(
    prop_dict: Dict[str, Any],
    hr_dict: Dict[str, Any]
) -> Tuple[str, List[str], List[str]]:
    """
    Stage 2: Post-Home-Report filter evaluation.
    Evaluates Council Tax Band, Floor Area, and Floor-Level Garden rules.
    Returns (status: 'MATCH' | 'DISQUALIFIED' | 'INSUFFICIENT_DATA', disqualification_reasons: List[str], missing_fields: List[str]).
    """
    hard_cfg = USER_PREFERENCES.get("hard_preferences", {})
    min_bedrooms = hard_cfg.get("min_bedrooms", 2)
    max_tax_band = (hard_cfg.get("max_council_tax_band") or "D").upper()
    min_area = hard_cfg.get("min_floor_area_m2", 45.0)
    require_garden = hard_cfg.get("require_garden_for_ground_floor", True)

    reasons = []
    missing_fields = []

    # 1. Re-check bedrooms
    bedrooms = prop_dict.get("bedrooms")
    if bedrooms is None:
        missing_fields.append("bedrooms")
    elif bedrooms < min_bedrooms:
        reasons.append(f"Bedrooms ({bedrooms}) below minimum threshold ({min_bedrooms})")

    # 2. Floor Area Check
    floor_area = hr_dict.get("floor_area_m2") or prop_dict.get("floor_area_m2")
    if floor_area is None:
        missing_fields.append("floor_area_m2")
    elif floor_area < min_area:
        reasons.append(f"Floor area ({floor_area} m²) below minimum threshold ({min_area} m²)")

    # 3. Council Tax Band Check
    tax_band = (hr_dict.get("council_tax_band") or prop_dict.get("council_tax_band") or "unknown").upper()
    if tax_band == "UNKNOWN":
        missing_fields.append("council_tax_band")
    elif tax_band in BAND_MAP and max_tax_band in BAND_MAP:
        if BAND_MAP[tax_band] > BAND_MAP[max_tax_band]:
            reasons.append(f"Council Tax Band ({tax_band}) exceeds maximum allowed ({max_tax_band})")

    # 4. Explicit Floor Level Garden Rule Semantics
    prop_type = (prop_dict.get("property_type") or "unknown").lower()
    floor_lvl = (prop_dict.get("floor_level") or "unknown").lower()
    garden = (hr_dict.get("garden_type") or prop_dict.get("garden_type") or "unknown").lower()

    title_lower = (prop_dict.get("title") or "").lower()
    address_lower = (prop_dict.get("address") or "").lower()
    is_required_floor = (
        floor_lvl in GARDEN_REQUIRED_FLOOR_LEVELS or
        "ground floor" in title_lower or "ground floor" in address_lower or
        "lower ground" in title_lower or "lower ground" in address_lower
    )

    if prop_type == "flat" and is_required_floor and require_garden:
        if garden == "unknown":
            missing_fields.append("garden_type")
        elif garden in ("none", "no"):
            reasons.append(f"Flat on floor level '{floor_lvl}' lacks private/shared garden access")

    if len(reasons) > 0:
        return "DISQUALIFIED", reasons, missing_fields

    if len(missing_fields) > 0:
        return "INSUFFICIENT_DATA", [f"Missing required property facts: {', '.join(missing_fields)}"], missing_fields

    return "MATCH", [], []
