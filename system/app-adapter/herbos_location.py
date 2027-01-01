#!/usr/bin/env python3
"""Geo-locate HerbOS city, coordinates, and timezone from the public network."""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from herbos_database import HerbOSDatabase

logger = logging.getLogger("herbos-location")

DEFAULT_HOME_CONFIG: Dict[str, Any] = {
    "weatherCity": "New Delhi",
    "weatherLat": 28.6139,
    "weatherLon": 77.2090,
    "timezone": "",
    "locationMode": "auto",
}

GEOJS_URL = "https://get.geojs.io/v1/ip/geo.json"
IPAPI_URL = "https://ipapi.co/json/"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
TIMEZONE_RE = re.compile(r"^[A-Za-z0-9_+\-]+(?:/[A-Za-z0-9_+\-]+)+$")


def _http_json(url: str, timeout: float = 4.0) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "HerbOS/1.7.2", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Expected a JSON object")
    return raw


def valid_timezone(name: str) -> bool:
    if not isinstance(name, str) or not TIMEZONE_RE.fullmatch(name):
        return False
    try:
        ZoneInfo(name)
        return True
    except ZoneInfoNotFoundError:
        return False


def _as_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def parse_geojs(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    city = str(payload.get("city") or payload.get("region") or "").strip()
    lat = _as_float(payload.get("latitude"))
    lon = _as_float(payload.get("longitude"))
    timezone = str(payload.get("timezone") or "").strip()
    if not city or lat is None or lon is None or not valid_timezone(timezone):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return {"city": city, "latitude": lat, "longitude": lon, "timezone": timezone, "source": "geojs"}


def parse_ipapi(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if payload.get("error"):
        return None
    city = str(payload.get("city") or payload.get("region") or "").strip()
    lat = _as_float(payload.get("latitude"))
    lon = _as_float(payload.get("longitude"))
    timezone = str(payload.get("timezone") or "").strip()
    if not city or lat is None or lon is None or not valid_timezone(timezone):
        return None
    return {"city": city, "latitude": lat, "longitude": lon, "timezone": timezone, "source": "ipapi"}


def parse_geocode(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    results = payload.get("results")
    if not isinstance(results, list) or not results:
        return None
    first = results[0] if isinstance(results[0], dict) else {}
    city = str(first.get("name") or "").strip()
    lat = _as_float(first.get("latitude"))
    lon = _as_float(first.get("longitude"))
    timezone = str(first.get("timezone") or "").strip()
    if not city or lat is None or lon is None:
        return None
    located = {"city": city, "latitude": lat, "longitude": lon, "source": "open-meteo"}
    if valid_timezone(timezone):
        located["timezone"] = timezone
    return located


def lookup_ip_location(fetch=_http_json) -> Optional[Dict[str, Any]]:
    for url, parser in ((GEOJS_URL, parse_geojs), (IPAPI_URL, parse_ipapi)):
        try:
            located = parser(fetch(url))
        except Exception as exc:
            logger.info("Location lookup failed for %s: %s", url, exc)
            continue
        if located:
            return located
    return None


def geocode_city(city: str, fetch=_http_json) -> Optional[Dict[str, Any]]:
    name = city.strip()
    if not name:
        return None
    query = urllib.parse.urlencode({"name": name, "count": 1, "language": "en", "format": "json"})
    try:
        return parse_geocode(fetch(f"{GEOCODE_URL}?{query}"))
    except Exception as exc:
        logger.info("City geocode failed for %s: %s", name, exc)
        return None


def apply_timezone(timezone: str) -> bool:
    if not valid_timezone(timezone):
        return False
    try:
        current = subprocess.run(
            ["timedatectl", "show", "-p", "Timezone", "--value"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if current.returncode == 0 and current.stdout.strip() == timezone:
            return True
        result = subprocess.run(
            ["timedatectl", "set-timezone", timezone],
            check=False,
            capture_output=True,
            text=True,
            timeout=8,
        )
        return result.returncode == 0
    except Exception as exc:
        logger.info("Could not set timezone %s: %s", timezone, exc)
        return False


def home_config(db: HerbOSDatabase) -> Dict[str, Any]:
    saved = db.get_namespace("home")
    out = dict(DEFAULT_HOME_CONFIG)
    out.update(saved)
    if out.get("locationMode") not in ("auto", "manual"):
        out["locationMode"] = "auto"
    return out


def save_location(db: HerbOSDatabase, located: Dict[str, Any], mode: str) -> Dict[str, Any]:
    db.set_kv("home", "weatherCity", located["city"])
    db.set_kv("home", "weatherLat", float(located["latitude"]))
    db.set_kv("home", "weatherLon", float(located["longitude"]))
    if located.get("timezone"):
        db.set_kv("home", "timezone", located["timezone"])
        apply_timezone(str(located["timezone"]))
    db.set_kv("home", "locationMode", mode)
    return home_config(db)


def sync_location(db: Optional[HerbOSDatabase] = None, fetch=_http_json) -> Dict[str, Any]:
    database = db or HerbOSDatabase()
    cfg = home_config(database)
    if cfg.get("timezone"):
        apply_timezone(str(cfg["timezone"]))
    if cfg.get("locationMode") == "manual":
        return cfg
    located = lookup_ip_location(fetch=fetch)
    if not located:
        return cfg
    return save_location(database, located, "auto")


def apply_manual_city(city: str, db: Optional[HerbOSDatabase] = None, fetch=_http_json) -> Dict[str, Any]:
    database = db or HerbOSDatabase()
    located = geocode_city(city, fetch=fetch) or {"city": city.strip() or DEFAULT_HOME_CONFIG["weatherCity"]}
    cfg = home_config(database)
    located.setdefault("latitude", cfg.get("weatherLat", DEFAULT_HOME_CONFIG["weatherLat"]))
    located.setdefault("longitude", cfg.get("weatherLon", DEFAULT_HOME_CONFIG["weatherLon"]))
    located.setdefault("timezone", cfg.get("timezone", ""))
    located["city"] = city.strip() or located["city"]
    return save_location(database, located, "manual")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync HerbOS location and timezone")
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--apply-timezone", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [HerbOS-LOCATION] %(message)s")
    db = HerbOSDatabase()
    if args.apply_timezone:
        cfg = home_config(db)
        return 0 if not cfg.get("timezone") or apply_timezone(str(cfg["timezone"])) else 1
    cfg = sync_location(db)
    print(json.dumps({"ok": True, "config": cfg}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
