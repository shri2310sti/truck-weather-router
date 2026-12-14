import json
import math
from datetime import datetime, timedelta, timezone

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import analysis, risk, weather
from .errors import UpstreamError, UserInputError
from .geo import cumulative, point_at
from .geocode import geocode
from .routing import get_routes

HEAT_HOURS = 49  # 0..48 inclusive


def _body(request):
    try:
        return json.loads(request.body or "{}")
    except ValueError:
        raise UserInputError("Request body must be JSON.")


def _depart(body):
    try:
        d = datetime.fromisoformat(str(body.get("departure")).replace("Z", "+00:00"))
    except ValueError:
        raise UserInputError("Departure must be an ISO 8601 date/time.")
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def _load(body):
    try:
        load = float(body.get("load_lb"))
    except (TypeError, ValueError):
        raise UserInputError("Load weight must be a number (lb).")
    if not 0 <= load <= 200000:
        raise UserInputError("Load weight must be between 0 and 200,000 lb.")
    return load


def _guard(fn):
    def wrapper(request, *a, **kw):
        try:
            return fn(request, *a, **kw)
        except UserInputError as e:
            return JsonResponse({"error": str(e)}, status=400)
        except UpstreamError as e:
            return JsonResponse({"error": str(e)}, status=502)
    wrapper.__name__ = fn.__name__
    return wrapper


@require_GET
def health(request):
    return JsonResponse({"ok": True})


def _corridor_points(routes, max_per_route=25, min_step_mi=15):
    pts = {}
    for r in routes:
        cum = cumulative(r["points"], r["distance_mi"])
        step = max(min_step_mi, r["distance_mi"] / max_per_route)
        d = 0.0
        while d < r["distance_mi"] + step:
            p = point_at(r["points"], cum, min(d, r["distance_mi"]))
            pts[weather.key_for(p)] = p
            d += step
    return [{"lat": k[0], "lon": k[1]} for k in pts]


@csrf_exempt
@require_POST
@_guard
def analyze(request):
    body = _body(request)
    depart, load = _depart(body), _load(body)
    interval = int(body.get("interval_mi", 25))
    if interval not in (10, 25, 50):
        raise UserInputError("Checkpoint interval must be 10, 25 or 50 miles.")
    weather.check_departure(depart)
    origin, dest = geocode(body.get("origin")), geocode(body.get("destination"))

    routes = get_routes(origin, dest)
    for i, r in enumerate(routes):
        r["id"], r["name"] = i, f"Route {'ABC'[i]}"
        r["checkpoints"] = analysis.make_checkpoints(r, depart, interval)
    latest = max(depart + timedelta(seconds=r["duration_s"]) for r in routes)
    keys = list(dict.fromkeys(weather.key_for((c["lat"], c["lon"])) for r in routes for c in r["checkpoints"]))
    if not body.get("weather"):
        # Phase 1: tell the browser which forecasts to fetch (from its own IP).
        return JsonResponse({
            "needs_weather": True,
            "weather_points": [{"lat": k[0], "lon": k[1]} for k in keys],
            "weather_days": max(1, min(weather.MAX_DAYS, weather.days_needed(latest))),
        })
    series = weather.parse_payload(body["weather"], keys)

    for r in routes:
        r["stats"] = analysis.score_route(r, r["checkpoints"], series, load)
    ranked = sorted(routes, key=analysis.rank_key)
    best = ranked[0]
    explanation = analysis.explain(best, ranked)

    out = []
    for r in routes:
        pts_ = r["points"]
        stride = max(1, len(pts_) // 900)
        out.append({
            "id": r["id"], "name": r["name"], "summary": r["summary"],
            "distance_mi": round(r["distance_mi"], 1), "duration_s": round(r["duration_s"]),
            "arrival": (depart + timedelta(seconds=r["duration_s"])).isoformat(),
            "rank": ranked.index(r) + 1, "recommended": r is best,
            "geometry": [[round(la, 5), round(lo, 5)] for la, lo in (pts_[::stride] + [pts_[-1]])],
            "checkpoints": [{k: v for k, v in c.items() if k != "segment_miles"} for c in r["checkpoints"]],
            "stats": r["stats"],
        })
    return JsonResponse({
        "origin": origin, "destination": dest, "departure": depart.isoformat(),
        "routes": out, "recommended_id": best["id"], "explanation": explanation,
        "corridor_points": _corridor_points(routes),
    })


@csrf_exempt
@require_POST
@_guard
def heatmap(request):
    """Hourly risk score (0-4) for each corridor point, hours 0..48 from departure."""
    body = _body(request)
    depart, load = _depart(body), _load(body)
    weather.check_departure(depart)
    points = body.get("points") or []
    if not 0 < len(points) <= 200:
        raise UserInputError("Provide between 1 and 200 points.")
    start = depart.replace(minute=0, second=0, microsecond=0)
    pts = [(float(p["lat"]), float(p["lon"])) for p in points]
    series = weather.parse_payload(body.get("weather"), [weather.key_for(p) for p in pts])
    out = []
    for p in pts:
        s = series[weather.key_for(p)]
        scores = []
        for h in range(HEAT_HOURS):
            w, r, sn, _ = weather.value_at(s, start + timedelta(hours=h))
            scores.append(risk.classify(w, r, sn, load)["level"])
        out.append({"lat": p[0], "lon": p[1], "scores": scores})
    return JsonResponse({"start": start.isoformat(), "hours": HEAT_HOURS, "points": out})
