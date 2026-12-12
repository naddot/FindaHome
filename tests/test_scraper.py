from pathlib import Path

import pytest

from src import listings_db, scraper

FIXTURES = Path(__file__).parent / "fixtures"
LISTING_5 = "https://espc.com/property/fixture-five/5"
LISTING_4 = "https://espc.com/property/fixture-four/4"


def card(url, price_text):
    return f'<div class="propertyWrap"><a href="{url.removeprefix("https://espc.com")}?cs=1">x</a> {price_text} </div>'


def test_clean_url():
    raw = "https://espc.com/property/34-strathearn-road-eh9-2ab/36377682?cs=1&sid=707503&p=1"
    assert scraper.clean_url(raw) == "https://espc.com/property/34-strathearn-road-eh9-2ab/36377682"


def test_parse_search_page_real_page():
    cards = scraper.parse_search_page((FIXTURES / "search_page.html").read_text(errors="ignore"))
    assert len(cards) == 12
    assert all(url.startswith("https://espc.com/property/") and "?" not in url for url in cards)
    assert all(c["price"] and c["price_type"] for c in cards.values())


@pytest.fixture
def fake_site(monkeypatch):
    """Search page 1 has two cards, page 2 is empty. Records which URLs were fetched."""
    site = {"price_5": "Offers over £290,000", "fetched": []}
    details = {LISTING_5: "listing_5.html", LISTING_4: "listing_4.html"}

    def fake_get(session, url):
        site["fetched"].append(url)
        if url.endswith("&p=1"):
            return card(LISTING_5, site["price_5"]) + card(LISTING_4, "Offers over £260,000")
        if url.endswith("&p=2"):
            return card(LISTING_5, site["price_5"])  # promoted listing repeated on the next page
        if url.endswith("&p=3"):
            return "<html></html>"
        return (FIXTURES / details[url]).read_text(errors="ignore")

    monkeypatch.setattr(scraper, "get", fake_get)
    monkeypatch.setattr(scraper.time, "sleep", lambda s: None)
    return site


def detail_fetches(site):
    return [u for u in site["fetched"] if "&p=" not in u]


def test_run_twice_then_price_change(fake_site, tmp_path):
    conn = listings_db.connect(tmp_path / "t.db")

    assert scraper.scrape(conn, max_pages=3) == {"new": 2, "repriced": 0, "unchanged": 0}
    assert len(detail_fetches(fake_site)) == 2

    fake_site["fetched"].clear()
    assert scraper.scrape(conn, max_pages=3) == {"new": 0, "repriced": 0, "unchanged": 2}
    assert detail_fetches(fake_site) == []  # known listings, same price: no detail fetch

    fake_site["price_5"] = "Offers over £280,000"
    assert scraper.scrape(conn, max_pages=3) == {"new": 0, "repriced": 1, "unchanged": 1}

    assert conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM listing_snapshots").fetchone()[0] == 6
    row = conn.execute("SELECT * FROM listings WHERE url = ?", (LISTING_5,)).fetchone()
    assert (row["postcode"], row["floor_area_m2"], row["council_tax_band"]) == ("EH15 2DT", 88.0, "D")


def test_low_fill_rate_raises_and_is_recorded(tmp_path):
    conn = listings_db.connect(tmp_path / "t.db")
    good = {f: 1 for f in scraper.CORE_FIELDS}
    scraper.check_fill_rates(conn, [good] * 5, "t1")  # all filled: fine

    broken = {**good, "postcode": None}
    with pytest.raises(scraper.ParserBroken, match="postcode"):
        scraper.check_fill_rates(conn, [broken] * 5, "t2")
    assert conn.execute("SELECT COUNT(*) FROM scrape_runs").fetchone()[0] == 2

    scraper.check_fill_rates(conn, [broken] * 2, "t3")  # too few pages to judge
