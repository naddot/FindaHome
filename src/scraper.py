import time
import re
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urljoin, urlparse

from config import (
    ESPC_SEARCH_URL,
    MAX_PAGES_TO_SCRAPE,
    USER_AGENT,
    REQUEST_TIMEOUT
)
from src.db import hash_url, save_or_update_property


def clean_url(raw_url: str) -> str:
    """Remove query parameters from property listing URL for canonical deduplication."""
    parsed = urlparse(raw_url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")


def parse_price_details(text: str) -> Tuple[Optional[int], str, str]:
    """
    Extract numerical listing_price, raw listing_price_text, and price_type.
    price_type: 'offers_over', 'fixed_price', 'offers_around', 'unknown'
    """
    if not text:
        return (None, "", "unknown")

    clean_t = text.strip()

    price_type = "unknown"
    if re.search(r'offers\s+over', clean_t, re.IGNORECASE):
        price_type = "offers_over"
    elif re.search(r'fixed\s+price', clean_t, re.IGNORECASE):
        price_type = "fixed_price"
    elif re.search(r'offers\s+(around|in\s+the\s+region|in\s+region)', clean_t, re.IGNORECASE):
        price_type = "offers_around"

    num_match = re.search(r'£\s*([\d,]+)', clean_t)
    price_int = None
    if num_match:
        try:
            price_int = int(num_match.group(1).replace(",", ""))
        except ValueError:
            price_int = None

    return (price_int, clean_t, price_type)


def parse_floor_level(text: str) -> str:
    """
    Parse canonical floor level from text:
    ('ground', 'basement', 'lower_ground', 'first', 'second', 'third', 'fourth_plus', 'unknown')
    """
    if not text:
        return "unknown"

    clean_t = text.lower()
    if "basement" in clean_t or "lower ground" in clean_t:
        return "basement"
    elif "ground floor" in clean_t or "g/1" in clean_t or "g/2" in clean_t or "ground" in clean_t:
        return "ground"
    elif "first floor" in clean_t or "1st floor" in clean_t or "1f1" in clean_t or "1f2" in clean_t or "1f3" in clean_t:
        return "first"
    elif "second floor" in clean_t or "2nd floor" in clean_t or "2f1" in clean_t or "2f2" in clean_t or "2f3" in clean_t:
        return "second"
    elif "third floor" in clean_t or "3rd floor" in clean_t or "3f1" in clean_t or "3f2" in clean_t or "3f3" in clean_t:
        return "third"
    elif "fourth floor" in clean_t or "4th floor" in clean_t or "top floor" in clean_t or "4f1" in clean_t or "5f1" in clean_t:
        return "fourth_plus"

    return "unknown"


def parse_property_characteristics(text: str) -> Tuple[Optional[int], str, str]:
    """
    Parse bedrooms count, property_type ('flat', 'house', 'maisonette', 'bungalow', 'studio', 'unknown'),
    and floor_level from text.
    """
    if not text:
        return (None, "unknown", "unknown")

    clean_t = text.lower()

    # Extract bedrooms
    bedrooms = None
    bed_match = re.search(r'(\d+)\s*(?:bed|bedroom)', clean_t)
    if bed_match:
        try:
            bedrooms = int(bed_match.group(1))
        except ValueError:
            bedrooms = None

    # Extract property type
    prop_type = "unknown"
    if "studio" in clean_t:
        prop_type = "studio"
        if bedrooms is None:
            bedrooms = 0
    elif "flat" in clean_t or "apartment" in clean_t or "tenement" in clean_t:
        prop_type = "flat"
    elif "house" in clean_t or "villa" in clean_t or "cottage" in clean_t or "terraced" in clean_t:
        prop_type = "house"
    elif "maisonette" in clean_t:
        prop_type = "maisonette"
    elif "bungalow" in clean_t:
        prop_type = "bungalow"

    floor_level = parse_floor_level(clean_t)

    return (bedrooms, prop_type, floor_level)


def fetch_listing_detail(url: str, headers: dict) -> Dict[str, Any]:
    """Fetch property detail page to get address, listing price, price type, bedrooms, property_type, floor_level, and PDF URL."""
    try:
        r = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        if r.status_code != 200:
            return {}

        soup = BeautifulSoup(r.text, "html.parser")

        # Extract address/title
        h1 = soup.find("h1")
        address = h1.text.strip() if h1 else ""

        # Extract price text
        price_el = soup.find(class_=lambda c: c and "price" in c.lower())
        price_raw_text = price_el.text.strip() if price_el else ""

        price_int, price_text, price_type = parse_price_details(price_raw_text)

        # Parse bedrooms, property type, floor level
        full_text = soup.get_text()
        bedrooms, prop_type, floor_level = parse_property_characteristics(address + " " + full_text[:1000])

        # Find Schedule or Home Report PDF URL
        pdf_url = None
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text_lower = a.text.strip().lower()
            if "/downloads/schedule/" in href or href.endswith(".pdf"):
                pdf_url = urljoin("https://espc.com", href)
                break
            elif "home-report" in href or "homereport" in text_lower or "home report" in text_lower:
                if not pdf_url:
                    pdf_url = urljoin("https://espc.com", href)

        return {
            "address": address,
            "listing_price": price_int,
            "listing_price_text": price_text,
            "price_type": price_type,
            "bedrooms": bedrooms,
            "property_type": prop_type,
            "floor_level": floor_level,
            "pdf_url": pdf_url or ""
        }
    except Exception as e:
        print(f"[Scraper] Error fetching detail page {url}: {e}")
        return {}


def scrape_espc_listings(max_pages: int = MAX_PAGES_TO_SCRAPE) -> List[Dict[str, Any]]:
    """
    Scrape ESPC search pages, extract listings, and insert/update database records.
    """
    headers = {"User-Agent": USER_AGENT}
    processed_properties = []

    for page in range(1, max_pages + 1):
        page_url = f"{ESPC_SEARCH_URL}&p={page}"
        print(f"[Scraper] Scraping page {page}: {page_url}")

        try:
            r = requests.get(page_url, headers=headers, timeout=REQUEST_TIMEOUT)
            if r.status_code != 200:
                print(f"[Scraper] Failed to fetch page {page}, status code: {r.status_code}")
                continue

            soup = BeautifulSoup(r.text, "html.parser")
            property_anchors = soup.find_all("a", href=True)

            seen_in_page = set()
            for anchor in property_anchors:
                href = anchor["href"]
                if "/property/" not in href or "/advice/" in href:
                    continue

                full_url = urljoin("https://espc.com", href)
                canonical = clean_url(full_url)
                u_hash = hash_url(canonical)

                if u_hash in seen_in_page:
                    continue
                seen_in_page.add(u_hash)

                time.sleep(0.5)  # Rate limiting

                # Fetch detail page
                detail_info = fetch_listing_detail(canonical, headers)

                anchor_text = anchor.text.strip()
                title_text = anchor_text if anchor_text else detail_info.get("address", "Edinburgh Property")

                bedrooms, prop_type, floor_level = parse_property_characteristics(title_text + " " + detail_info.get("address", ""))
                if not bedrooms:
                    bedrooms = detail_info.get("bedrooms")
                if prop_type == "unknown":
                    prop_type = detail_info.get("property_type", "unknown")
                if floor_level == "unknown":
                    floor_level = detail_info.get("floor_level", "unknown")

                from src.scoring import canonicalize_neighborhood
                raw_n, can_n = canonicalize_neighborhood(detail_info.get("address", "") + " " + title_text)

                prop_dict = {
                    "url_hash": u_hash,
                    "url": canonical,
                    "title": title_text,
                    "address": detail_info.get("address", ""),
                    "listing_price": detail_info.get("listing_price"),
                    "listing_price_text": detail_info.get("listing_price_text", ""),
                    "price_type": detail_info.get("price_type", "unknown"),
                    "bedrooms": bedrooms,
                    "property_type": prop_type,
                    "floor_level": floor_level,
                    "neighborhood_raw": raw_n,
                    "neighborhood_canonical": can_n,
                    "aspect_source": "listing",
                    "garden_source": "listing",
                    "heating_source": "listing",
                    "glazing_source": "listing",
                    "council_tax_source": "listing",
                    "pdf_url": detail_info.get("pdf_url", "")
                }

                res = save_or_update_property(prop_dict)
                prop_dict["property_id"] = res["property_id"]
                prop_dict["is_new"] = res["is_new"]
                prop_dict["price_dropped"] = res.get("price_dropped", False)
                processed_properties.append(prop_dict)

                status_str = "Discovered NEW" if res["is_new"] else "Updated existing"
                print(f"[Scraper] {status_str} property #{res['property_id']}: {canonical}")

        except Exception as e:
            print(f"[Scraper] Error scraping page {page}: {e}")

        time.sleep(1.0)

    print(f"[Scraper] Completed page loop. Total processed properties: {len(processed_properties)}")
    return processed_properties
