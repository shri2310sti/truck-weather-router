"""Weather helpers.

Forecasts are fetched by the *browser* straight from Open-Meteo (see
frontend/src/weather.js) and posted to the API. Open-Meteo throttles shared
cloud IPs (e.g. free Render instances), whereas each visitor has their own IP.
The server validates the payload and does all risk calculations.

Payload: {"lat,lon": {"start": ISO-UTC, "wind": [mph], "rain": [in/hr], "snow": [in/hr]}}
keyed by coordinates rounded to 0.1 deg (Open-Meteo's native grid, ~11 km).
"""
from datetime import datetime, timedelta, timezone

from .errors import UserInputError

MAX_DAYS = 16


def key_for(p):
    return (round(p[0], 1), round(p[1], 1))


def wkey(k):
    return f"{k[0]:.1f},{k[1]:.1f}"


def days_needed(until):
    return (until.date() - datetime.now(timezone.utc).date()).days + 1


def check_departure(depart):
    now = datetime.now(timezone.utc)
    if depart < now - timedelta(hours=1):
        raise UserInputError("Departure time is in the past.")
    if depart > now + timedelta(days=MAX_DAYS - 2):
        raise UserInputError(f"Forecasts only cover about {MAX_DAYS - 2} days ahead.")


def parse_payload(payload, keys):
    """Validate client-supplied forecasts and return {key: series}."""
    if not isinstance(payload, dict):
        raise UserInputError("Weather data is missing or malformed.")
    out = {}
    for k in keys:
        s = payload.get(wkey(k))
        try:
            wind, rain, snow = ([float(v or 0) for v in s[f]] for f in ("wind", "rain", "snow"))
            start = datetime.fromisoformat(s["start"].replace("Z", "+00:00"))
        except (TypeError, KeyError, ValueError):
            raise UserInputError(f"Weather data missing for {wkey(k)}.")
        if not wind or not (len(wind) == len(rain) == len(snow)):
            raise UserInputError(f"Weather data malformed for {wkey(k)}.")
        out[k] = {"start": start if start.tzinfo else start.replace(tzinfo=timezone.utc),
                  "wind": wind, "rain": rain, "snow": snow}
    return out


def value_at(series, when):
    """Forecast at `when` (nearest hour). Returns (wind, rain, snow, beyond_forecast)."""
    idx = round((when - series["start"]).total_seconds() / 3600)
    last = len(series["wind"]) - 1
    beyond = idx > last
    idx = max(0, min(idx, last))
    return series["wind"][idx], series["rain"][idx], series["snow"][idx], beyond
