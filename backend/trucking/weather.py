"""Hourly forecasts from Open-Meteo (free, no API key).

Units requested: wind mph; rain in mm/h and snowfall in cm/h, converted to in/hr.
Series are cached per ~1 km grid cell for 15 minutes.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from django.core.cache import cache

from .errors import UpstreamError, UserInputError

URL = "https://api.open-meteo.com/v1/forecast"
CHUNK = 40
MAX_DAYS = 16


def _key(p):
    # Open-Meteo's grid is ~0.1 deg (~11 km), so finer rounding adds nothing
    # and only multiplies API calls (which are rate-limited per location).
    return (round(p[0], 1), round(p[1], 1))


def _get(params):
    """GET with retry/backoff on 429 and 5xx."""
    last = None
    for attempt in range(4):
        try:
            r = requests.get(URL, params=params, timeout=30)
            if r.status_code == 429 or r.status_code >= 500:
                last = f"{r.status_code} from weather service"
                time.sleep(min(float(r.headers.get("Retry-After", 2 ** attempt)), 8))
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            last = str(e)
            time.sleep(2 ** attempt)
    raise UpstreamError(f"Weather service is busy, please retry in a minute ({last}).")


def _fetch_chunk(points, days):
    data = _get({
        "latitude": ",".join(f"{p[0]:.1f}" for p in points),
        "longitude": ",".join(f"{p[1]:.1f}" for p in points),
        "hourly": "wind_speed_10m,rain,snowfall",
        "wind_speed_unit": "mph", "timezone": "GMT", "forecast_days": days,
    })
    data = data if isinstance(data, list) else [data]
    out = []
    for item in data:
        h = item["hourly"]
        out.append({
            "start": datetime.fromisoformat(h["time"][0]).replace(tzinfo=timezone.utc),
            "wind": [v or 0.0 for v in h["wind_speed_10m"]],
            "rain": [(v or 0.0) / 25.4 for v in h["rain"]],        # mm/h -> in/hr
            "snow": [(v or 0.0) / 2.54 for v in h["snowfall"]],    # cm/h -> in/hr
        })
    return out


def days_needed(until):
    now = datetime.now(timezone.utc)
    return (until.date() - now.date()).days + 1


def check_departure(depart):
    now = datetime.now(timezone.utc)
    if depart < now - timedelta(hours=1):
        raise UserInputError("Departure time is in the past.")
    if depart > now + timedelta(days=MAX_DAYS - 2):
        raise UserInputError(f"Forecasts only cover about {MAX_DAYS - 2} days ahead.")


def fetch_series(points, until):
    """points: iterable of (lat, lon). Returns {rounded_key: series}."""
    days = max(1, min(MAX_DAYS, days_needed(until)))
    keys = list(dict.fromkeys(_key(p) for p in points))
    result, missing = {}, []
    for k in keys:
        hit = cache.get(("wx", k, days))
        if hit:
            result[k] = hit
        else:
            missing.append(k)
    chunks = [missing[i:i + CHUNK] for i in range(0, len(missing), CHUNK)]
    with ThreadPoolExecutor(max_workers=2) as ex:
        for chunk, series in zip(chunks, ex.map(lambda c: _fetch_chunk(c, days), chunks)):
            for k, s in zip(chunk, series):
                cache.set(("wx", k, days), s, 900)
                result[k] = s
    return result


def value_at(series, when):
    """Forecast at `when` (nearest hour). Returns (wind, rain, snow, beyond_forecast)."""
    idx = round((when - series["start"]).total_seconds() / 3600)
    last = len(series["wind"]) - 1
    beyond = idx > last
    idx = max(0, min(idx, last))
    return series["wind"][idx], series["rain"][idx], series["snow"][idx], beyond


def key_for(point):
    return _key(point)