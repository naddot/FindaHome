"""SQLite storage for the listings schema in src/schema.sql."""
import sqlite3
from pathlib import Path

SCHEMA = (Path(__file__).parent / "schema.sql").read_text()
FACT_COLUMNS = (
    "address", "postcode", "postcode_district", "bedrooms", "bathrooms", "property_type", "floor_level",
    "floor_area_m2", "epc_rating", "council_tax_band", "tenure", "has_garden", "has_balcony", "key_features",
)
SNAPSHOT_COLUMNS = ("price", "price_text", "price_type")


def connect(path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def latest_price(conn, url):
    """Return (listing_id, latest price) for a known listing, or None if the URL is new."""
    row = conn.execute(
        """SELECT l.id, (SELECT price FROM listing_snapshots s WHERE s.listing_id = l.id
                         ORDER BY observed_at DESC LIMIT 1) AS price
           FROM listings l WHERE l.url = ?""",
        (url,),
    ).fetchone()
    return None if row is None else (row["id"], row["price"])


def save_listing(conn, url, facts, now) -> int:
    """Insert or refresh a listing from parsed detail-page facts and add this run's snapshot."""
    values = {c: facts[c] for c in FACT_COLUMNS}
    existing = latest_price(conn, url)
    if existing is None:
        cols = ", ".join(("url", *values, "first_seen", "last_seen"))
        marks = ", ".join("?" * (len(values) + 3))
        listing_id = conn.execute(
            f"INSERT INTO listings ({cols}) VALUES ({marks})", (url, *values.values(), now, now)
        ).lastrowid
    else:
        listing_id = existing[0]
        sets = ", ".join(f"{c} = ?" for c in values)
        conn.execute(f"UPDATE listings SET {sets}, last_seen = ? WHERE id = ?", (*values.values(), now, listing_id))
    add_snapshot(conn, listing_id, facts, now)
    return listing_id


def add_snapshot(conn, listing_id, price_fields, now):
    conn.execute(
        "INSERT INTO listing_snapshots (listing_id, observed_at, price, price_text, price_type) VALUES (?, ?, ?, ?, ?)",
        (listing_id, now, *(price_fields[c] for c in SNAPSHOT_COLUMNS)),
    )


def touch_listing(conn, listing_id, price_fields, now):
    """Known listing, price unchanged: record that it is still listed."""
    conn.execute("UPDATE listings SET last_seen = ? WHERE id = ?", (now, listing_id))
    add_snapshot(conn, listing_id, price_fields, now)
