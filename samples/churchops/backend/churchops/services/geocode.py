import os
import math
from urllib.parse import quote_plus

import requests
from dotenv import load_dotenv

# Make sure .env is loaded (safe to call multiple times)
load_dotenv()

MAPBOX_TOKEN = os.getenv("MAPBOX_TOKEN")


class GeocodeError(Exception):
    """Custom error for geocoding problems."""
    pass


def _ensure_token():
    if not MAPBOX_TOKEN:
        raise GeocodeError("MAPBOX_TOKEN is not set in environment/.env")


def geocode_one(address: str):
    """
    Geocode a single address using Mapbox.
    Returns dict: {lat, lon, place_name} or None if nothing found.
    """
    _ensure_token()

    address = (address or "").strip()
    if not address:
        return None

    url = f"https://api.mapbox.com/geocoding/v5/mapbox.places/{quote_plus(address)}.json"

    params = {
        "access_token": MAPBOX_TOKEN,
        "limit": 1,
        "autocomplete": "true",
        # You can constrain to Canada if you like:
        # "country": "ca",
    }

    try:
        resp = requests.get(url, params=params, timeout=5)
        resp.raise_for_status()
    except requests.RequestException as exc:
        # In production you might want to log this
        raise GeocodeError(f"Error calling Mapbox: {exc}") from exc

    data = resp.json()
    features = data.get("features") or []
    if not features:
        return None

    feature = features[0]
    center = feature.get("center") or []
    if len(center) != 2:
        return None

    lon, lat = center
    place_name = feature.get("place_name", address)

    return {
        "lat": float(lat),
        "lon": float(lon),
        "place_name": place_name,
    }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Compute distance in kilometers between two lat/lon points
    using the Haversine formula.
    """
    R = 6371.0  # Earth radius in km

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c