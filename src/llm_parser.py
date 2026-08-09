import json
import re
from typing import Dict, Any, Optional, Tuple
from google import genai
from google.genai import types

from config import GEMINI_API_KEY


def parse_deterministic_regex(text: str, listing_price_fallback: Optional[int] = None) -> Dict[str, Any]:
    """
    Deterministic regex extractor for Home Report PDF text.
    Extracts: valuation, epc_rating, floor_area_m2, report_date,
               council_tax_band, garden_type, glazing_type, aspect, heating_type
    """
    valuation = 0
    epc_rating = "Unknown"
    floor_area_m2 = None
    report_date = ""
    council_tax_band = "unknown"
    garden_type = "unknown"
    glazing_type = "unknown"
    aspect = "unknown"
    heating_type = "unknown"
    confidence = "LOW"

    if text:
        # 1. Valuation Regex
        val_patterns = [
            r'(?:market\s+value|single\s+survey\s+valuation|home\s+report\s+valuation)\s*[:\-\s]*£?\s*([\d,]+)',
            r'valuation\s*[:\-\s]*£?\s*([\d,]+)',
            r'valued\s+at\s*£?\s*([\d,]+)'
        ]

        for pat in val_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                try:
                    parsed_val = int(m.group(1).replace(",", ""))
                    if 50000 <= parsed_val <= 5000000:
                        valuation = parsed_val
                        confidence = "HIGH"
                        break
                except ValueError:
                    pass

        # 2. EPC Rating Regex
        epc_patterns = [
            r'(?:epc|energy\s+efficiency|energy\s+rating|current\s+rating)\s*[:\-\s]*band\s*([A-G])\b',
            r'(?:epc|energy\s+efficiency|energy\s+rating|current\s+rating)\s*[:\-\s]*([A-G])\b'
        ]

        for pat in epc_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                epc_rating = m.group(1).upper()
                break

        # 3. Floor Area (m²) Regex
        area_patterns = [
            r'(?:gross\s+internal\s+floor\s+area|floor\s+area|total\s+area)\s*[:\-\s]*([\d\.]+)\s*(?:m²|m2|sq\s*m)',
            r'([\d\.]+)\s*(?:m²|m2|sq\s*m)\s*(?:approx|or\s+thereabouts)?'
        ]

        for pat in area_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                try:
                    parsed_area = float(m.group(1))
                    if 15.0 <= parsed_area <= 1000.0:
                        floor_area_m2 = round(parsed_area, 1)
                        break
                except ValueError:
                    pass

        # 4. Report Date Regex
        date_patterns = [
            r'(?:date\s+of\s+inspection|date\s+of\s+report|report\s+date|dated)\s*[:\-\s]*(\d{1,2}\s+[A-Za-z]+\s+\d{4})',
            r'(?:date\s+of\s+inspection|date\s+of\s+report|report\s+date|dated)\s*[:\-\s]*(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{4})'
        ]

        for pat in date_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                report_date = m.group(1).strip()
                break

        # 5. Council Tax Band Regex
        tax_m = re.search(r'(?:council\s+tax\s+band|council\s+tax)\s*[:\-\s]*band\s*([A-H])\b', text, re.IGNORECASE)
        if not tax_m:
            tax_m = re.search(r'(?:council\s+tax\s+band|council\s+tax)\s*[:\-\s]*([A-H])\b', text, re.IGNORECASE)
        if tax_m:
            council_tax_band = tax_m.group(1).upper()

        # 6. Garden Access Regex
        lower_text = text.lower()
        if "private garden" in lower_text:
            garden_type = "private"
        elif "shared garden" in lower_text or "communal garden" in lower_text:
            garden_type = "shared"
        elif "balcony" in lower_text or "roof terrace" in lower_text:
            garden_type = "balcony"
        elif "no garden" in lower_text:
            garden_type = "none"

        # 7. Glazing Type Regex
        if "double glazing" in lower_text or "double glazed" in lower_text:
            glazing_type = "double"
        elif "secondary glazing" in lower_text or "secondary glazed" in lower_text:
            glazing_type = "secondary"
        elif "single glazing" in lower_text or "single glazed" in lower_text:
            glazing_type = "single"

        # 8. Aspect / Orientation Regex
        if "south-west" in lower_text or "south west" in lower_text or "south-westerly" in lower_text:
            aspect = "south_west"
        elif "south facing" in lower_text or "southerly" in lower_text or "south aspect" in lower_text:
            aspect = "south"
        elif "west facing" in lower_text or "westerly" in lower_text or "west aspect" in lower_text:
            aspect = "west"
        elif "east facing" in lower_text or "easterly" in lower_text:
            aspect = "east"
        elif "north facing" in lower_text or "northerly" in lower_text:
            aspect = "north"

        # 9. Heating Type Regex
        if "gas central heating" in lower_text or "gas-fired" in lower_text or "mains gas" in lower_text:
            heating_type = "gas_central"
        elif "electric heating" in lower_text or "electric heaters" in lower_text:
            heating_type = "electric"
        elif "storage heaters" in lower_text or "storage heating" in lower_text:
            heating_type = "storage"

    # Fallback to listing price if valuation not found
    if valuation == 0 and listing_price_fallback:
        valuation = listing_price_fallback
        confidence = "MEDIUM"

    return {
        "valuation": valuation,
        "epc_rating": epc_rating,
        "floor_area_m2": floor_area_m2,
        "report_date": report_date,
        "council_tax_band": council_tax_band,
        "garden_type": garden_type,
        "glazing_type": glazing_type,
        "aspect": aspect,
        "heating_type": heating_type,
        "confidence": confidence
    }


def parse_with_gemini_fallback(text: str) -> Optional[Dict[str, Any]]:
    """
    Call Gemini API as secondary fallback when deterministic regex extraction fails.
    """
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        return None

    if not text or len(text) < 20:
        return None

    prompt = (
        "You are an expert Scottish property document parser.\n"
        "Extract the official Home Report Valuation in GBP (integer), EPC rating (letter grade A-G), "
        "total internal floor area in square meters (float or integer), official report date (string), "
        "Council Tax Band (letter A-H), Garden access ('private', 'shared', 'balcony', 'none'), "
        "Glazing type ('double', 'single', 'secondary'), Aspect ('south', 'south_west', 'west', 'east', 'north'), "
        "and Heating type ('gas_central', 'electric', 'storage').\n"
        "Return strictly as JSON with keys 'valuation' (integer), 'epc_rating' (string), "
        "'floor_area_m2' (float or null), 'report_date' (string or null), 'council_tax_band' (string or null), "
        "'garden_type' (string), 'glazing_type' (string), 'aspect' (string), and 'heating_type' (string).\n\n"
        f"DOCUMENT TEXT:\n{text[:12000]}"
    )

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1
            )
        )

        if response and response.text:
            data = json.loads(response.text.strip())
            valuation = int(data.get("valuation", 0))
            epc = str(data.get("epc_rating", "Unknown")).upper().strip()
            area = data.get("floor_area_m2")
            float_area = float(area) if area is not None else None
            rep_date = str(data.get("report_date", "") or "").strip()
            ct_band = str(data.get("council_tax_band", "unknown") or "unknown").strip().upper()

            if valuation > 0:
                print(f"[LLM Parser] Gemini Fallback extracted -> Valuation: £{valuation:,}, EPC: {epc}, Area: {float_area}m², Band: {ct_band}")
                return {
                    "valuation": valuation,
                    "epc_rating": epc,
                    "floor_area_m2": float_area,
                    "report_date": rep_date,
                    "council_tax_band": ct_band,
                    "garden_type": str(data.get("garden_type", "unknown")).lower(),
                    "glazing_type": str(data.get("glazing_type", "unknown")).lower(),
                    "aspect": str(data.get("aspect", "unknown")).lower(),
                    "heating_type": str(data.get("heating_type", "unknown")).lower(),
                    "valuation_source": "gemini",
                    "aspect_source": "gemini",
                    "garden_source": "gemini",
                    "heating_source": "gemini",
                    "glazing_source": "gemini",
                    "council_tax_source": "gemini",
                    "data_quality": "HIGH"
                }
    except Exception as e:
        print(f"[LLM Parser] Gemini API call failed: {e}")

    return None


def parse_home_report_data(text: str, listing_price_fallback: Optional[int] = None) -> Dict[str, Any]:
    """
    Primary interface for unstructured data extraction.
    Step 1: Deterministic regex parsing.
    Step 2: Gemini API fallback if deterministic regex fails.
    """
    det_res = parse_deterministic_regex(text, listing_price_fallback)
    val = det_res["valuation"]
    epc = det_res["epc_rating"]
    area = det_res["floor_area_m2"]
    rep_date = det_res["report_date"]
    conf = det_res["confidence"]

    if val > 0 and conf == "HIGH":
        print(f"[LLM Parser] Deterministic regex success -> Valuation: £{val:,}, EPC: {epc}, Area: {area}m², Band: {det_res['council_tax_band']}")
        return {
            "valuation": val,
            "epc_rating": epc,
            "floor_area_m2": area,
            "report_date": rep_date,
            "council_tax_band": det_res["council_tax_band"],
            "garden_type": det_res["garden_type"],
            "glazing_type": det_res["glazing_type"],
            "aspect": det_res["aspect"],
            "heating_type": det_res["heating_type"],
            "valuation_source": "home_report_regex",
            "aspect_source": "home_report_regex",
            "garden_source": "home_report_regex",
            "heating_source": "home_report_regex",
            "glazing_source": "home_report_regex",
            "council_tax_source": "home_report_regex",
            "data_quality": "HIGH"
        }

    gemini_res = parse_with_gemini_fallback(text)
    if gemini_res:
        return gemini_res

    quality = "MEDIUM" if val > 0 else "LOW"
    return {
        "valuation": val,
        "epc_rating": epc,
        "floor_area_m2": area,
        "report_date": rep_date,
        "council_tax_band": det_res["council_tax_band"],
        "garden_type": det_res["garden_type"],
        "glazing_type": det_res["glazing_type"],
        "aspect": det_res["aspect"],
        "heating_type": det_res["heating_type"],
        "valuation_source": "home_report_regex",
        "aspect_source": "home_report_regex",
        "garden_source": "home_report_regex",
        "heating_source": "home_report_regex",
        "glazing_source": "home_report_regex",
        "council_tax_source": "home_report_regex",
        "data_quality": quality
    }
