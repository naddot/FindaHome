"""Geocode listings and measure straight-line distance to the places in config/places.yaml."""
import math
import time

import requests
import yaml

from config import BASE_DIR, LISTINGS_DB_PATH, REQUEST_TIMEOUT
from src import listings_db

PLACES_PATH = BASE_DIR / "config" / "places.yaml"
POSTCODES_URL = "https://api.postcodes.io/postcodes"  # bulk lookup, 100 per request
KINDS = ("work", "gym", "friend", "supermarket", "coffee", "wine", "beer", "pub")  # same as listing_distances.place_kind


def geocode(postcodes):
    """Return {postcode: (lat, lon)} for the postcodes postcodes.io knows. Unknown ones are left out."""
    found = {}
    unique = sorted(set(postcodes))
    for i in range(0, len(unique), 100):
        response = requests.post(POSTCODES_URL, json={"postcodes": unique[i:i + 100]}, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        for item in response.json()["result"]:
            if item["result"]:
                found[item["query"]] = (item["result"]["latitude"], item["result"]["longitude"])
    return found


def haversine_m(lat1, lon1, lat2, lon2) -> int:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return round(2 * 6371000 * math.asin(math.sqrt(a)))


def load_places(path=PLACES_PATH):
    """Read places.yaml and add lat/lon to each place. Raises on a bad kind or an unknown postcode."""
    places = yaml.safe_load(path.read_text())["places"]
    for place in places:
        if place["kind"] not in KINDS:
            raise ValueError(f"{place['name']}: kind '{place['kind']}' not one of {KINDS}")
    coords = geocode(p["postcode"] for p in places)
    missing = [p["name"] for p in places if p["postcode"] not in coords]
    if missing:
        raise ValueError(f"postcode not found for: {missing}")
    return [{**p, "lat": coords[p["postcode"]][0], "lon": coords[p["postcode"]][1]} for p in places]


def update_distances(conn, places) -> dict:
    """Fill lat/lon for listings that lack it, then rewrite each listing's distances to every place."""
    started = time.monotonic()
    todo = conn.execute("SELECT id, postcode FROM listings WHERE lat IS NULL AND postcode IS NOT NULL").fetchall()
    coords = geocode(r["postcode"] for r in todo)
    for r in todo:
        if r["postcode"] in coords:
            conn.execute("UPDATE listings SET lat = ?, lon = ? WHERE id = ?", (*coords[r["postcode"]], r["id"]))

    listings = conn.execute("SELECT id, lat, lon FROM listings WHERE lat IS NOT NULL").fetchall()
    for listing in listings:
        for place in places:
            metres = haversine_m(listing["lat"], listing["lon"], place["lat"], place["lon"])
            conn.execute(
                """INSERT INTO listing_distances (listing_id, place_name, place_kind, straight_line_m) VALUES (?, ?, ?, ?)
                   ON CONFLICT (listing_id, place_name) DO UPDATE SET straight_line_m = excluded.straight_line_m""",
                (listing["id"], place["name"], place["kind"], metres),
            )
    conn.commit()
    stats = {"geocoded": len(coords), "listings_measured": len(listings), "places": len(places)}
    print(f"[places] {stats} in {time.monotonic() - started:.1f}s")
    return stats


if __name__ == "__main__":
    update_distances(listings_db.connect(LISTINGS_DB_PATH), load_places())
