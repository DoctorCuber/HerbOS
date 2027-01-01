import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "system" / "app-adapter"))

from herbos_database import HerbOSDatabase
from herbos_location import apply_manual_city, geocode_city, lookup_ip_location, parse_geojs, sync_location


def test_parse_geojs_payload():
    located = parse_geojs({
        "city": "Lisbon",
        "latitude": "38.7223",
        "longitude": "-9.1393",
        "timezone": "Europe/Lisbon",
    })
    assert located["city"] == "Lisbon"
    assert located["timezone"] == "Europe/Lisbon"
    assert parse_geojs({"city": "Nowhere"}) is None


def test_ip_lookup_and_manual_city_geocode(tmp_path, monkeypatch):
    db = HerbOSDatabase(db_path=tmp_path / "herbos.db")
    monkeypatch.setattr("herbos_location.apply_timezone", lambda timezone: True)

    def fetch(url: str):
        if "geojs" in url:
            return {
                "city": "Seattle",
                "latitude": "47.6062",
                "longitude": "-122.3321",
                "timezone": "America/Los_Angeles",
            }
        if "geocoding-api.open-meteo.com" in url:
            return {
                "results": [{
                    "name": "Chicago",
                    "latitude": 41.8781,
                    "longitude": -87.6298,
                    "timezone": "America/Chicago",
                }]
            }
        raise AssertionError(url)

    located = lookup_ip_location(fetch=fetch)
    assert located["city"] == "Seattle"
    cfg = sync_location(db, fetch=fetch)
    assert cfg["weatherCity"] == "Seattle"
    assert cfg["locationMode"] == "auto"
    assert cfg["timezone"] == "America/Los_Angeles"

    manual = apply_manual_city("Chicago", db, fetch=fetch)
    assert manual["weatherCity"] == "Chicago"
    assert manual["locationMode"] == "manual"
    assert abs(manual["weatherLat"] - 41.8781) < 0.001
    assert geocode_city("Chicago", fetch=fetch)["timezone"] == "America/Chicago"

    kept = sync_location(db, fetch=fetch)
    assert kept["weatherCity"] == "Chicago"
    assert kept["locationMode"] == "manual"
