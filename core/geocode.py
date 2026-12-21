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
    if key:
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
            if results:
                pos = results[0].get("position") or {}
                lat, lon = pos.get("lat"), pos.get("lon")
                if lat is not None and lon is not None:
                    coords = (float(lat), float(lon))
                    _GEOCODE_CACHE[cleaned] = coords
                    return coords
        except Exception:
            pass

    # Free fallback: OpenStreetMap Nominatim (no API key required)
    nom_params = urllib.parse.urlencode({"q": cleaned, "format": "json", "limit": 1})
    nom_url = f"https://nominatim.openstreetmap.org/search?{nom_params}"
    try:
        req = urllib.request.Request(
            nom_url,
            method="GET",
            headers={"User-Agent": "CrisisSwarm/1.0"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            results = json.loads(resp.read().decode("utf-8"))
        if results:
            lat, lon = results[0].get("lat"), results[0].get("lon")
            if lat is not None and lon is not None:
                coords = (float(lat), float(lon))
                _GEOCODE_CACHE[cleaned] = coords
                return coords
    except Exception:
        pass

    _GEOCODE_CACHE[cleaned] = None
    return None
