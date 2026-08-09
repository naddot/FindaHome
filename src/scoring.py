from typing import Dict, Any, Tuple, List
from config import USER_PREFERENCES, NEIGHBORHOOD_MAPPING


def canonicalize_neighborhood(address_text: str) -> Tuple[str, str]:
    """
    Canonicalize neighborhood names using alias mappings.
    Returns (raw_neighborhood, canonical_neighborhood).
    """
    if not address_text:
        return "unknown", "unknown"

    clean_t = address_text.lower()

    for alias, canonical in NEIGHBORHOOD_MAPPING.items():
        if alias in clean_t:
            return alias, canonical

    for pref in USER_PREFERENCES.get("soft_preferences", {}).get("preferred_neighborhoods", []):
        if pref.lower() in clean_t:
            return pref.lower(), pref.lower()

    return "unknown", "unknown"


def calculate_financial_score(fin_eval: Dict[str, Any]) -> float:
    """
    Calculate 0-100 Financial Affordability Score (50% overall weight).
    Uses continuous piece-wise linear function:
      - cash <= £18,000: 100.0
      - £18,000 < cash <= £21,000: 80.0 to 100.0
      - £21,000 < cash <= £23,000 (NEAR_LIMIT): 50.0 to 80.0
      - cash > £23,000 (UNAFFORDABLE): 50.0 * (23000 / cash) (smoothly decreasing from 50.0)
    All outputs strictly clamped to [0.0, 100.0].
    """
    cash_req = fin_eval.get("cash_required", 21000.0)

    if cash_req <= 18000.0:
        score = 100.0
    elif cash_req <= 21000.0:
        score = 80.0 + 20.0 * ((21000.0 - cash_req) / 3000.0)
    elif cash_req <= 23000.0:
        score = 50.0 + 30.0 * ((23000.0 - cash_req) / 2000.0)
    else:
        score = 50.0 * (23000.0 / cash_req)

    return round(max(0.0, min(100.0, score)), 1)


def calculate_quality_score(
    prop_dict: Dict[str, Any],
    hr_dict: Dict[str, Any],
    fin_eval: Dict[str, Any]
) -> float:
    """
    Calculate 0-100 Property Quality Score (25% overall weight).
    Base Component Weights:
      - EPC rating (0.25)
      - Valuation / Listing ratio (0.35)
      - Price per m² (0.25)
      - Total floor space (0.15)
    Dynamically renormalizes component weights if floor_area_m2 or valuation ratio is missing.
    Strictly clamped to [0.0, 100.0].
    """
    weights = []
    scores = []

    # 1. EPC Rating Score (Base weight: 0.25)
    epc = str(hr_dict.get("epc_rating") or prop_dict.get("epc_rating") or "Unknown").upper()
    epc_map = {"A": 100.0, "B": 90.0, "C": 75.0, "D": 60.0, "E": 40.0, "F": 20.0}
    epc_score = epc_map.get(epc, 50.0)
    weights.append(0.25)
    scores.append(epc_score)

    # 2. Valuation to Listing Ratio Score (Base weight: 0.35)
    val_ratio = fin_eval.get("valuation_to_listing_ratio")
    if val_ratio is not None and val_ratio > 0:
        if val_ratio >= 1.05:
            val_ratio_score = 100.0
        elif val_ratio >= 1.00:
            val_ratio_score = 85.0
        elif val_ratio >= 0.95:
            val_ratio_score = 70.0
        else:
            val_ratio_score = 50.0
        weights.append(0.35)
        scores.append(val_ratio_score)

    # 3. Price per m² Score (Base weight: 0.25)
    price_per_m2 = fin_eval.get("price_per_m2")
    if price_per_m2 is not None and price_per_m2 > 0:
        if price_per_m2 <= 2500.0:
            m2_price_score = 100.0
        elif price_per_m2 <= 3000.0:
            m2_price_score = 85.0
        elif price_per_m2 <= 3500.0:
            m2_price_score = 70.0
        else:
            m2_price_score = 50.0
        weights.append(0.25)
        scores.append(m2_price_score)

    # 4. Total Space m² Score (Base weight: 0.15)
    area = hr_dict.get("floor_area_m2") or prop_dict.get("floor_area_m2")
    if area is not None and area > 0:
        if area >= 80.0:
            space_score = 100.0
        elif area >= 65.0:
            space_score = 85.0
        elif area >= 50.0:
            space_score = 70.0
        else:
            space_score = 50.0
        weights.append(0.15)
        scores.append(space_score)

    # Renormalize component weights back to 1.0 (100%)
    total_w = sum(weights)
    if total_w > 0:
        raw_quality = sum(s * (w / total_w) for s, w in zip(scores, weights))
    else:
        raw_quality = 50.0

    return round(max(0.0, min(100.0, raw_quality)), 1)


def calculate_preference_score(
    prop_dict: Dict[str, Any],
    hr_dict: Dict[str, Any]
) -> Tuple[float, List[str], Dict[str, float]]:
    """
    Calculate 0-100 Normalized Personal Preference Score (25% overall weight).
    Returns (preference_score, highlights, breakdown_dict).
    Outputs strictly clamped to [0.0, 100.0].
    """
    soft_cfg = USER_PREFERENCES.get("soft_preferences", {})
    weights = soft_cfg.get("weights", {})
    pref_neighborhoods = [n.lower() for n in soft_cfg.get("preferred_neighborhoods", [])]

    points = 0.0
    max_possible_points = 60.0  # Theoretical maximum points pool
    highlights = []
    breakdown = {}

    # 1. Garden / Outdoor Space
    garden = (hr_dict.get("garden_type") or prop_dict.get("garden_type") or "unknown").lower()
    if garden == "private":
        w = float(weights.get("private_garden", 15))
        points += w
        breakdown["private_garden"] = w
        highlights.append(f"🏡 Private Garden (+{int(w)} pts)")
    elif garden == "shared":
        w = float(weights.get("shared_garden", 8))
        points += w
        breakdown["shared_garden"] = w
        highlights.append(f"🌳 Shared Garden (+{int(w)} pts)")
    elif garden == "balcony":
        w = float(weights.get("balcony", 10))
        points += w
        breakdown["balcony"] = w
        highlights.append(f"🪴 Balcony/Terrace (+{int(w)} pts)")

    # 2. Aspect / Orientation
    aspect = (hr_dict.get("aspect") or prop_dict.get("aspect") or "unknown").lower()
    if aspect in ("south", "south_west"):
        w = float(weights.get("south_aspect", 10))
        points += w
        breakdown["south_aspect"] = w
        highlights.append(f"☀️ South/South-West Facing Aspect (+{int(w)} pts)")
    elif aspect == "west":
        w = float(weights.get("west_aspect", 6))
        points += w
        breakdown["west_aspect"] = w
        highlights.append(f"🌅 West Facing Aspect (+{int(w)} pts)")

    # 3. Glazing
    glazing = (hr_dict.get("glazing_type") or prop_dict.get("glazing_type") or "unknown").lower()
    if glazing == "double":
        w = float(weights.get("double_glazing", 8))
        points += w
        breakdown["double_glazing"] = w
        highlights.append(f"🪟 Double Glazing (+{int(w)} pts)")

    # 4. Heating
    heating = (hr_dict.get("heating_type") or prop_dict.get("heating_type") or "unknown").lower()
    if heating == "gas_central":
        w = float(weights.get("gas_heating", 5))
        points += w
        breakdown["gas_heating"] = w
        highlights.append(f"🔥 Gas Central Heating (+{int(w)} pts)")

    # 5. Preferred Neighborhood
    _, address_canonical = canonicalize_neighborhood(prop_dict.get("address") or prop_dict.get("title") or "")
    for area in pref_neighborhoods:
        if area in address_canonical:
            w = float(weights.get("preferred_area", 12))
            points += w
            breakdown["preferred_area"] = w
            highlights.append(f"📍 Preferred Neighborhood: {area.title()} (+{int(w)} pts)")
            break

    normalized_score = round(max(0.0, min(100.0, (points / max_possible_points) * 100.0)), 1)
    return normalized_score, highlights, breakdown


def score_property(
    prop_dict: Dict[str, Any],
    hr_dict: Dict[str, Any],
    fin_eval: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Objective scoring triad matrix v3.2:
    - Financial Score (50%)
    - Property Quality Score (25%)
    - Personal Preference Score (25%)
    All scores strictly clamped to [0.0, 100.0].
    Returns structured scoring dictionary.
    """
    fin_score = calculate_financial_score(fin_eval)
    qual_score = calculate_quality_score(prop_dict, hr_dict, fin_eval)
    pref_score, highlights, pref_breakdown = calculate_preference_score(prop_dict, hr_dict)

    overall_score = round(
        max(0.0, min(100.0, (fin_score * 0.50) + (qual_score * 0.25) + (pref_score * 0.25))),
        1
    )

    base_highlights = []
    cash_req = fin_eval.get("cash_required", 0.0)
    affordability = fin_eval.get("affordability_state", "UNAFFORDABLE")
    if affordability == "AFFORDABLE":
        base_highlights.append(f"🟢 Fully within £21k cash limit (£{cash_req:,.2f} total cash required)")
    elif affordability == "NEAR_LIMIT":
        base_highlights.append(f"🟡 Near £21k limit (£{cash_req:,.2f} total cash required)")

    hr_val = hr_dict.get("valuation", 0)
    val_premium = fin_eval.get("valuation_premium_percent")
    val_ratio = fin_eval.get("valuation_to_listing_ratio")
    if val_ratio and val_ratio >= 1.0:
        prem_str = f" (+{val_premium:.1f}% vs listing)" if val_premium else ""
        base_highlights.append(f"✅ HR Valuation meets or exceeds listing price (£{hr_val:,}{prem_str})")

    all_highlights = base_highlights + highlights

    return {
        "financial_score": fin_score,
        "quality_score": qual_score,
        "preference_score": pref_score,
        "overall_score": overall_score,
        "highlights": all_highlights,
        "quality_breakdown": {
            "quality_score": qual_score
        },
        "preference_breakdown": pref_breakdown,
        "score_breakdown": {
            "financial": fin_score,
            "quality": qual_score,
            "preferences": pref_score,
            "overall": overall_score
        }
    }
