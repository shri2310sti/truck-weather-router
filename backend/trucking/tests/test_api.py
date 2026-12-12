import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase

from trucking import weather


def fake_routes(o, d):
    def mk(offset, dur):
        pts = [(40 + offset, -100 + i * 0.1) for i in range(0, 101)]  # ~530 mi
        return {"points": pts, "distance_mi": 500.0 + offset * 10, "duration_s": dur, "summary": "via I-80"}
    return [mk(0, 30000), mk(0.5, 32000), mk(1.0, 36000)]


def fake_series(points, until):
    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    n = 24 * 4
    out = {}
    for p in points:
        k = weather.key_for(p)
        wind = [50.0 if k[0] < 40.3 else 10.0] * n     # route A is windy
        out[k] = {"start": start, "wind": wind, "rain": [0.0] * n, "snow": [0.0] * n}
    return out


class ApiTests(SimpleTestCase):
    def post(self, path, payload):
        return self.client.post(path, json.dumps(payload), content_type="application/json")

    @mock.patch("trucking.views.weather.fetch_series", side_effect=fake_series)
    @mock.patch("trucking.views.get_routes", side_effect=fake_routes)
    @mock.patch("trucking.views.geocode", side_effect=lambda q: {"lat": 40.0, "lon": -100.0, "name": q})
    def test_analyze_and_heatmap(self, *_):
        dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        r = self.post("/api/analyze", {"origin": "A", "destination": "B", "departure": dep, "load_lb": 35000, "interval_mi": 50})
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        a = j["routes"][0]
        self.assertTrue(a["stats"]["blocked"])           # 50 mph + 35k lb -> No Travel
        self.assertNotEqual(j["recommended_id"], 0)
        self.assertEqual(sum(1 for x in j["routes"] if x["recommended"]), 1)
        h = self.post("/api/heatmap", {"points": j["corridor_points"], "departure": dep, "load_lb": 35000})
        self.assertEqual(h.status_code, 200)
        self.assertEqual(len(h.json()["points"][0]["scores"]), 49)

    def test_validation(self):
        r = self.post("/api/analyze", {"origin": "A", "destination": "B", "departure": "nope", "load_lb": 1})
        self.assertEqual(r.status_code, 400)
