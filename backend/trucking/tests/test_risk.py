from datetime import datetime, timezone

from django.test import SimpleTestCase

from trucking import analysis, risk
from trucking.geo import segment_miles, sample_distances


class RiskTests(SimpleTestCase):
    def test_wind_bands(self):
        got = [risk.wind_level(v) for v in (0, 24.9, 25, 34.9, 35, 44.9, 45, 54.9, 55, 80)]
        self.assertEqual(got, [0, 0, 1, 1, 2, 2, 3, 3, 4, 4])

    def test_rain_bands(self):
        got = [risk.rain_level(v) for v in (0, 0.099, 0.10, 0.25, 0.26, 0.50, 0.51, 1.0, 1.01)]
        self.assertEqual(got, [0, 0, 1, 1, 2, 2, 3, 3, 4])

    def test_snow_bands(self):
        got = [risk.snow_level(v) for v in (0, 0.49, 0.5, 1.0, 1.1, 2.0, 2.1, 3.0, 3.1)]
        self.assertEqual(got, [0, 0, 1, 1, 2, 2, 3, 3, 4])

    def test_load_rules(self):
        self.assertEqual(risk.classify(55, 0, 0, 0)["level"], risk.NO_TRAVEL)
        self.assertEqual(risk.classify(50, 0, 0, 30000)["level"], risk.SEVERE)   # not > 30,000
        self.assertEqual(risk.classify(50, 0, 0, 30001)["level"], risk.NO_TRAVEL)
        self.assertEqual(risk.classify(40, 0, 0, 40000)["level"], risk.HIGH)     # not > 40,000
        self.assertEqual(risk.classify(40, 0, 0, 40001)["level"], risk.SEVERE)

    def test_worst_factor_wins(self):
        c = risk.classify(10, 0.6, 0.6, 10000)
        self.assertEqual((c["level"], c["driver"]), (risk.SEVERE, "rain"))


class GeoAndRankTests(SimpleTestCase):
    def test_segments_cover_route(self):
        ds = sample_distances(120, 50)
        self.assertEqual(ds, [0, 50, 100, 120])
        self.assertAlmostEqual(sum(segment_miles(ds)), 120)

    def test_ranking_order(self):
        def r(nt, sev, high, avg, dur):
            return {"stats": {"no_travel_miles": nt, "severe_miles": sev, "high_miles": high, "avg_risk": avg}, "duration_s": dur}
        fast_but_severe = r(0, 20, 0, 0.5, 100)
        slow_but_calm = r(0, 0, 30, 0.9, 900)
        self.assertIs(min([fast_but_severe, slow_but_calm], key=analysis.rank_key), slow_but_calm)
        a, b = r(0, 0, 10, 1.02, 500), r(0, 0, 10, 1.04, 300)   # same bucket -> faster wins
        self.assertIs(min([a, b], key=analysis.rank_key), b)
