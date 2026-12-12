"""Scrape ESPC Edinburgh search pages into the listings database.

Every run adds one price snapshot per listing seen. The detail page is fetched only for new listings
or when the price on the search card changed.
"""
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from config import ESPC_SEARCH_URL, LISTINGS_DB_PATH, MAX_PAGES_TO_SCRAPE, REQUEST_TIMEOUT, USER_AGENT
from src import listings_db
from src.listing_parser import parse_listing_page, parse_price

BASE_URL = "https://espc.com"
PAGE_DELAY_S = 1.0
CORE_FIELDS = ("price", "postcode", "bedrooms", "epc_rating", "council_tax_band")  # about 90% or more filled on live pages
MIN_FILL_RATE = 0.8
MIN_PAGES_TO_JUDGE = 5  # too few detail pages in a run says nothing about the layout


class ParserBroken(RuntimeError):
    pass


def check_fill_rates(conn, parsed, now):
    """Record fill rates of the core fields for this run's parsed pages. Raise if any is below MIN_FILL_RATE."""
    if not parsed:
        return
    rates = {f: round(sum(p[f] is not None for p in parsed) / len(parsed), 2) for f in CORE_FIELDS}
    conn.execute("INSERT INTO scrape_runs VALUES (?, ?, ?)", (now, len(parsed), json.dumps(rates)))
    conn.commit()
    print(f"[scraper] fill rates over {len(parsed)} parsed pages: {rates}")
    low = {f: r for f, r in rates.items() if r < MIN_FILL_RATE}
    if low and len(parsed) >= MIN_PAGES_TO_JUDGE:
        raise ParserBroken(f"fill rate below {MIN_FILL_RATE} for {low}: ESPC layout probably changed, rebuild src/listing_parser.py")


def clean_url(raw_url: str) -> str:
    """Drop the query string so the same listing always has the same URL."""
    parsed = urlparse(raw_url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")


def parse_search_page(html: str) -> dict:
    """Return {canonical url: {price, price_text, price_type}} for each listing card on a search page."""
    soup = BeautifulSoup(html, "html.parser")
    cards = {}
    for anchor in soup.select('a[href*="/property/"]'):
        card = anchor.find_parent(class_="propertyWrap")
        if card is None:
            continue
        url = clean_url(urljoin(BASE_URL, anchor["href"]))
        price, price_text, price_type = parse_price(re.sub(r"\s+", " ", card.get_text(" ", strip=True)))
        cards[url] = {"price": price, "price_text": price_text, "price_type": price_type}
    return cards


def get(session, url):
    response = session.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.text


def scrape(conn, max_pages: int = MAX_PAGES_TO_SCRAPE) -> dict:
    started = time.monotonic()
    now = datetime.now(timezone.utc).isoformat()
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    counts = {"new": 0, "repriced": 0, "unchanged": 0}
    parsed = []
    seen = set()  # the same listing can appear on several result pages (promoted ones)

    for page in range(1, max_pages + 1):
        cards = parse_search_page(get(session, f"{ESPC_SEARCH_URL}&p={page}"))
        print(f"[scraper] page {page}: {len(cards)} listings")
        if not cards:
            break  # past the last results page
        for url, card in cards.items():
            if url in seen:
                continue
            seen.add(url)
            known = listings_db.latest_price(conn, url)
            if known is not None and known[1] == card["price"]:
                listings_db.touch_listing(conn, known[0], card, now)
                counts["unchanged"] += 1
            else:
                time.sleep(0.5)
                facts = parse_listing_page(get(session, url))
                listings_db.save_listing(conn, url, facts, now)
                parsed.append(facts)
                counts["new" if known is None else "repriced"] += 1
            conn.commit()
        time.sleep(PAGE_DELAY_S)

    check_fill_rates(conn, parsed, now)
    print(f"[scraper] {counts} in {time.monotonic() - started:.1f}s")
    return counts


if __name__ == "__main__":
    scrape(listings_db.connect(LISTINGS_DB_PATH))
