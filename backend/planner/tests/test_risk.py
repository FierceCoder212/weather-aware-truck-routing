from django.test import SimpleTestCase

from planner.services.risk import RAIN, SNOW, WIND, RiskLevel, assess

L, M, H, S, N = RiskLevel


class BandTests(SimpleTestCase):
    def test_wind_bands(self):
        cases = [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, N), (80, N)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(WIND.classify(value), expected)

    def test_rain_bands(self):
        cases = [(0, L), (0.09, L), (0.10, M), (0.24, M), (0.25, H), (0.49, H), (0.50, S), (1.00, S), (1.01, N)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(RAIN.classify(value), expected)

    def test_snow_bands(self):
        cases = [(0, L), (0.49, L), (0.5, M), (0.99, M), (1.0, H), (1.99, H), (2.0, S), (3.0, S), (3.01, N)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(SNOW.classify(value), expected)


class AssessTests(SimpleTestCase):
    def test_worst_factor_wins(self):
        result = assess(wind_mph=30, rain_in_hr=0.6, snow_in_hr=0, load_lb=10_000)
        self.assertEqual(result.level, S)
        self.assertTrue(any("Rain" in r for r in result.reasons))

    def test_calm_weather_is_low_without_reasons(self):
        result = assess(5, 0, 0, 45_000)
        self.assertEqual(result.level, L)
        self.assertEqual(result.reasons, [])

    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(assess(55, 0, 0, 0).level, N)

    def test_45_54_mph_heavy_load_is_no_travel(self):
        self.assertEqual(assess(50, 0, 0, 30_001).level, N)
        self.assertEqual(assess(50, 0, 0, 30_000).level, S)  # rule is strictly "> 30,000 lb"

    def test_35_44_mph_heavy_load_is_severe(self):
        self.assertEqual(assess(40, 0, 0, 40_001).level, S)
        self.assertEqual(assess(40, 0, 0, 40_000).level, H)

    def test_load_rule_does_not_lower_other_factors(self):
        # Heavy load escalates wind to Severe, but No Travel snow still dominates.
        self.assertEqual(assess(40, 0, 3.5, 45_000).level, N)

    def test_load_rule_reason_is_reported(self):
        result = assess(38, 0, 0, 42_000)
        self.assertTrue(any("Load rule" in r for r in result.reasons))
