"""Azure Maps Search Fuzzy geocoding helper."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Dict, Optional, Tuple

from config import settings

_GEOCODE_CACHE: Dict[str, Optional[Tuple[float, float]]] = {}


def geocode(query: str) -> Optional[Tuple[float, float]]:
    """Geocode a place query via Azure Maps Search Fuzzy API.

    Returns (lat, lon) or None on any failure or when AZURE_MAPS_KEY is missing.
    Never raises and never logs the request URL.
    """
    cleaned = (query or "").strip()
    if not cleaned:
        return None

    if cleaned in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cleaned]

    key = getattr(settings, "AZURE_MAPS_KEY", None)
    if not key:
        return None

    params = urllib.parse.urlencode({
        "api-version": "1.0",
        "subscription-key": key,
        "query": cleaned,
        "limit": 1,
    })
    url = f"https://atlas.microsoft.com/search/fuzzy/json?{params}"

    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results") or []
        if not results:
            _GEOCODE_CACHE[cleaned] = None
            return None
        pos = results[0].get("position") or {}
        lat = pos.get("lat")
        lon = pos.get("lon")
        if lat is None or lon is None:
            _GEOCODE_CACHE[cleaned] = None
            return None
        coords = (float(lat), float(lon))
        _GEOCODE_CACHE[cleaned] = coords
        return coords
    except Exception:
        _GEOCODE_CACHE[cleaned] = None
        return None
