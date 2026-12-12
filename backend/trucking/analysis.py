"""Checkpoint generation, per-route risk scoring and route ranking."""
from datetime import timedelta

from . import risk, weather
from .geo import cumulative, point_at, sample_distances, segment_miles


def make_checkpoints(route, depart, interval_mi):
    pts = route["points"]
    cum = cumulative(pts, route["distance_mi"])
    total = route["distance_mi"]
    ds = sample_distances(total, interval_mi)
    segs = segment_miles(ds)
    out = []
    for d, seg in zip(ds, segs):
        lat, lon = point_at(pts, cum, d)
        eta = depart + timedelta(seconds=route["duration_s"] * (d / total if total else 0))
        out.append({"mile": round(d, 1), "lat": lat, "lon": lon, "eta": eta, "segment_miles": seg})
    return out


def score_route(route, checkpoints, series_map, load_lb):
    sev = high = nt = weighted = 0.0
    for cp in checkpoints:
        wind, rain, snow, beyond = weather.value_at(series_map[weather.key_for((cp["lat"], cp["lon"]))], cp["eta"])
        c = risk.classify(wind, rain, snow, load_lb)
        cp.update(wind_mph=round(wind, 1), rain_in_hr=round(rain, 3), snow_in_hr=round(snow, 3),
                  level=c["level"], risk=c["label"], driver=c["driver"], load_rule=c["load_rule"],
                  beyond_forecast=beyond, eta=cp["eta"].isoformat())
        m = cp["segment_miles"]
        weighted += c["level"] * m
        if c["level"] == risk.NO_TRAVEL:
            nt += m
        elif c["level"] == risk.SEVERE:
            sev += m
        elif c["level"] == risk.HIGH:
            high += m
    total = route["distance_mi"] or 1
    return {
        "no_travel_miles": round(nt, 1), "severe_miles": round(sev, 1), "high_miles": round(high, 1),
        "avg_risk": round(weighted / total, 2),
        "max_level": max(c["level"] for c in checkpoints),
        "blocked": nt > 0,
    }


def rank_key(r):
    s = r["stats"]
    # Lexicographic preference from the brief; No Travel miles are worse than
    # Severe so they come first. Average risk is rounded to 1 decimal so that
    # trivially different averages fall through to travel time.
    return (s["no_travel_miles"], s["severe_miles"], s["high_miles"], round(s["avg_risk"], 1), r["duration_s"])


def explain(best, ranked):
    b = best["stats"]
    if best["stats"]["blocked"]:
        return "Every route crosses a No Travel zone for this load and time. Consider delaying departure; this one has the least exposure."
    if len(ranked) == 1:
        return "Only one route was available."
    o = ranked[1]
    os_ = o["stats"]
    for field, label in (("no_travel_miles", "No Travel"), ("severe_miles", "Severe"), ("high_miles", "High")):
        if b[field] != os_[field]:
            return f"Fewest {label}-risk miles ({b[field]} vs {os_[field]} on {o['name']})."
    if round(b["avg_risk"], 1) != round(os_["avg_risk"], 1):
        return f"Lowest average weather risk ({b['avg_risk']} vs {os_['avg_risk']} on {o['name']})."
    return "Routes carry similar weather risk, so this is the quickest."
