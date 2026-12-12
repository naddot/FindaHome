import pytest

from src import listings_db, places


def test_haversine_known_distance():
    # Edinburgh Castle to Arthur's Seat is about 1.6 km
    assert 1500 < places.haversine_m(55.9486, -3.1999, 55.9442, -3.1618) < 2600
    assert places.haversine_m(55.95, -3.2, 55.95, -3.2) == 0


def fake_geocode(postcodes):
    known = {"EH5 2QS": (55.9725, -3.2287), "EH4 1QE": (55.9544, -3.2138), "EH1 1YZ": (55.9500, -3.1900)}
    return {p: known[p] for p in postcodes if p in known}


def test_update_distances(tmp_path, monkeypatch):
    monkeypatch.setattr(places, "geocode", fake_geocode)
    conn = listings_db.connect(tmp_path / "t.db")
    for url, pc in (("a", "EH5 2QS"), ("b", "EH4 1QE"), ("c", "ZZ99 9ZZ"), ("d", None)):
        conn.execute("INSERT INTO listings (url, postcode, first_seen, last_seen) VALUES (?, ?, 'x', 'x')", (url, pc))
    work = {"name": "Work", "kind": "work", "postcode": "EH1 1YZ", "lat": 55.95, "lon": -3.19}

    stats = places.update_distances(conn, [work])
    assert stats["listings_measured"] == 2  # unknown postcode and missing postcode are skipped, not guessed
    assert conn.execute("SELECT COUNT(*) FROM listing_distances").fetchone()[0] == 2

    places.update_distances(conn, [work])  # rerun overwrites, no duplicates
    assert conn.execute("SELECT COUNT(*) FROM listing_distances").fetchone()[0] == 2


def test_load_places_rejects_bad_kind(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text("places:\n  - {name: X, kind: cinema, postcode: 'EH1 1YZ'}\n")
    with pytest.raises(ValueError, match="cinema"):
        places.load_places(f)
