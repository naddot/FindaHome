import sqlite3
from pathlib import Path

import pytest

SCHEMA = (Path(__file__).parent.parent / "src" / "schema.sql").read_text()


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.execute("PRAGMA foreign_keys = ON")
    c.executescript(SCHEMA)
    return c


def add_listing(c, url="https://espc.com/property/a"):
    return c.execute(
        "INSERT INTO listings (url, first_seen, last_seen) VALUES (?, '2026-12-09', '2026-12-09')", (url,)
    ).lastrowid


def test_schema_is_rerunnable(conn):
    conn.executescript(SCHEMA)


def test_url_is_unique(conn):
    add_listing(conn)
    with pytest.raises(sqlite3.IntegrityError):
        add_listing(conn)


def test_bad_property_type_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO listings (url, property_type, first_seen, last_seen) VALUES ('u', 'castle', 'x', 'x')"
        )


def test_snapshot_needs_real_listing(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO listing_snapshots (listing_id, observed_at) VALUES (999, 'x')")


def test_one_snapshot_per_run(conn):
    lid = add_listing(conn)
    conn.execute("INSERT INTO listing_snapshots (listing_id, observed_at, price) VALUES (?, 't1', 250000)", (lid,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO listing_snapshots (listing_id, observed_at, price) VALUES (?, 't1', 240000)", (lid,))


def test_bad_council_tax_band_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO listings (url, council_tax_band, first_seen, last_seen) VALUES ('u', 'Z', 'x', 'x')")


def test_floor_area_must_be_positive(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO listings (url, floor_area_m2, first_seen, last_seen) VALUES ('u', 0, 'x', 'x')")


def test_one_distance_per_listing_and_place(conn):
    lid = add_listing(conn)
    row = "INSERT INTO listing_distances (listing_id, place_name, place_kind, straight_line_m) VALUES (?, 'Gym', 'gym', 800)"
    conn.execute(row, (lid,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(row, (lid,))


def test_distance_needs_real_listing(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO listing_distances VALUES (999, 'Gym', 'gym', 800, NULL)")
