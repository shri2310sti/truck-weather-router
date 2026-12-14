# Weather-Aware Truck Routing

React + Django app that generates 3 driving routes, samples weather at each checkpoint **at the truck's estimated arrival time**, scores risk with load-aware rules, and recommends the safest route. A 0–48 h heatmap slider shows corridor weather risk.

**Live app:** _add URL_ · **API:** _add URL_ · **Walkthrough:** _add Loom link_

## Stack and third-party APIs (all free, no keys)
| Need | Service | Notes |
|---|---|---|
| Geocoding | Nominatim (OSM) | cached 24 h; also accepts `lat,lon` |
| Routing | OSRM public demo | up to 3 routes; via-point fallback to force distinct alternatives. Set `OSRM_BASE_URL` to self-host or swap provider |
| Weather | Open-Meteo hourly forecast | wind (mph), rain (mm/h→in/hr), snowfall (cm/h→in/hr). **Fetched by the browser**, because Open-Meteo rate-limits shared cloud IPs (free Render returned HTTP 429). The API validates it and does all risk logic |

## Run locally
```bash
# API
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver            # http://localhost:8000
python manage.py test                 # 9 tests

# UI
cd frontend && cp .env.example .env && npm install && npm run dev
```

## How it works
1. `POST /api/analyze` (called twice: first returns the checkpoint locations to fetch, then the browser sends forecasts back) – geocode → 3 routes → checkpoints every 10/25/50 mi → ETA per checkpoint (`departure + duration × distance fraction`) → forecast value at that hour → risk → stats → ranking.
2. `POST /api/heatmap` – hourly risk (0–4) for ~75 corridor points, hours 0–48. Sent once; the slider is **purely client-side** and only calls `setLatLngs` on one heat layer, so scrubbing is instant.

### Risk rules (`backend/trucking/risk.py`)
Per checkpoint the worst of wind / rain / snow wins. Load rules then modify wind: ≥55 mph → No Travel (any load); 45–54 mph and >30,000 lb → No Travel; 35–44 mph and >40,000 lb → at least Severe.
Boundary conventions, since the brief's ranges overlap at edges: wind is lower-inclusive (35 = High); rain/snow upper-inclusive (0.25 = Moderate, >1.00 = No Travel). Load thresholds are strict (>).

### Recommendation (`analysis.py`)
Each checkpoint "owns" the road half-way to its neighbours (`segment_miles`), so risk miles sum to route length. Routes sort lexicographically by: **No Travel miles → Severe miles → High miles → average risk (distance-weighted, 0–4, rounded to 0.1) → duration**. No Travel is placed first because it is strictly worse than Severe. If every route is blocked the UI says so and suggests delaying.

## Assumptions and limits
- OSRM uses a car profile; durations are multiplied by `TRUCK_TIME_FACTOR` (1.10). No HGV restrictions, breaks or traffic.
- Wind uses sustained 10 m wind speed, not gusts.
- Forecast covers ~14 days; later departures are rejected. If a trip outlasts the loaded forecast, the last value is used and the checkpoint is flagged.
- Weather is sampled on Open-Meteo's ~11 km grid; ETA is distance-proportional along the route.
- Public OSRM/Nominatim are rate-limited demo services. Fine for review; self-host or use ORS/Mapbox for production.

## Deploy
- **API (Render):** New → Blueprint → this repo (`render.yaml`). Set `CORS_ALLOWED_ORIGINS` to the frontend URL.
- **UI (Vercel/Netlify):** root `frontend`, build `npm run build`, output `dist`, env `VITE_API_URL=<API URL>`.

## Layout
```
backend/trucking/  geo.py risk.py routing.py weather.py geocode.py analysis.py views.py tests/
frontend/src/      App.jsx MapView.jsx api.js risk.js
```
