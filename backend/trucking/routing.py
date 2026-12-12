"""Generate up to 3 distinct driving routes via OSRM.

OSRM's `alternatives` often returns only 1-2 routes, so if we have fewer than 3
we force diversity by routing through a via-point offset perpendicular to the
straight line between origin and destination.
"""
import math
from collections import defaultdict

import requests
from django.conf import settings

from .errors import UpstreamError, UserInputError
from .geo import haversine

M_TO_MI = 0.000621371


def _osrm(coords, alternatives):
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    try:
        r = requests.get(
            f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}",
            params={"alternatives": "3" if alternatives else "false", "overview": "full",
                    "geometries": "geojson", "steps": "true"},
            timeout=30,
        )
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise UpstreamError(f"Routing service unavailable: {e}")
    if j.get("code") != "Ok":
        raise UserInputError(f"No drivable route found ({j.get('code')}).")
    return j["routes"]


def _summary(route):
    dist = defaultdict(float)
    for leg in route.get("legs", []):
        for s in leg.get("steps", []):
            label = (s.get("ref") or s.get("name") or "").split(";")[0].strip()
            if label:
                dist[label] += s["distance"]
    top = sorted(dist, key=dist.get, reverse=True)[:3]
    return "via " + ", ".join(top) if top else "via local roads"


def _normalize(route):
    pts = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
    return {
        "points": pts,
        "distance_mi": route["distance"] * M_TO_MI,
        "duration_s": route["duration"] * settings.TRUCK_TIME_FACTOR,
        "summary": _summary(route),
    }


def _same(a, b):
    return abs(a["distance_mi"] - b["distance_mi"]) / a["distance_mi"] < 0.01 and \
        abs(a["duration_s"] - b["duration_s"]) / a["duration_s"] < 0.01


def _add(found, cand):
    if not any(_same(cand, f) for f in found):
        found.append(cand)


def _via_point(o, d, frac):
    mid = ((o[0] + d[0]) / 2, (o[1] + d[1]) / 2)
    kx = math.cos(math.radians(mid[0]))
    dx, dy = (d[1] - o[1]) * kx, d[0] - o[0]
    n = math.hypot(dx, dy) or 1.0
    off_deg = frac * haversine(o, d) / 69.0
    return (mid[0] + (dx / n) * off_deg, mid[1] + (-dy / n) * off_deg / kx)


def get_routes(origin, dest, want=3):
    o, d = (origin["lat"], origin["lon"]), (dest["lat"], dest["lon"])
    found = []
    for r in _osrm([o, d], True):
        _add(found, _normalize(r))
    for frac in (0.15, -0.15, 0.30, -0.30):
        if len(found) >= want:
            break
        try:
            for r in _osrm([o, _via_point(o, d, frac), d], False)[:1]:
                cand = _normalize(r)
                if cand["duration_s"] <= 1.8 * min(f["duration_s"] for f in found):
                    _add(found, cand)
        except (UpstreamError, UserInputError):
            continue
    found.sort(key=lambda r: r["duration_s"])
    return found[:want]
