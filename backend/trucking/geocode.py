import re

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import UpstreamError, UserInputError

_LATLON = re.compile(r"^\s*(-?\d+(\.\d+)?)\s*,\s*(-?\d+(\.\d+)?)\s*$")


def geocode(query):
    """Return {'lat','lon','name'} for free text (Nominatim) or a 'lat,lon' string."""
    query = (query or "").strip()
    if not query:
        raise UserInputError("Origin and destination are required.")
    m = _LATLON.match(query)
    if m:
        return {"lat": float(m.group(1)), "lon": float(m.group(3)), "name": query}
    key = "geo:" + query.lower()
    hit = cache.get(key)
    if hit:
        return hit
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        raise UpstreamError(f"Geocoding service unavailable: {e}")
    if not data:
        raise UserInputError(f"Could not find a location for '{query}'.")
    out = {"lat": float(data[0]["lat"]), "lon": float(data[0]["lon"]), "name": data[0]["display_name"]}
    cache.set(key, out, 86400)
    return out
