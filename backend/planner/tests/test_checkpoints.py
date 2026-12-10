from datetime import datetime, timezone

from django.test import SimpleTestCase

from planner.services.checkpoints import assess_checkpoints, place_checkpoints
from planner.services.geo import METERS_PER_MILE
from planner.services.risk import RiskLevel
from planner.services.timeline import HOUR, build_timeline
from planner.services.weather import Series, snap

LINE = [(30.0 + i * 0.1, -95.0) for i in range(101)]  # ~690 miles due north
DEPARTURE = datetime(2030, 1, 1, 0, 0, tzinfo=timezone.utc)


def flat_series(hours: int, wind: float = 5.0, rain: float = 0.0, snow: float = 0.0) -> Series:
    return Series(
        t0=DEPARTURE.timestamp(), wind=[wind] * hours, gust=[None] * hours, rain=[rain] * hours, snow=[snow] * hours
    )


class PlacementTests(SimpleTestCase):
    def setUp(self):
        self.timeline = build_timeline(LINE, None, 12 * HOUR, hos=True)

    def test_spacing_and_destination(self):
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                cps = place_checkpoints(self.timeline, interval)
                miles = [cp.distance_m / METERS_PER_MILE for cp in cps]
                self.assertEqual(miles[0], 0)
                self.assertAlmostEqual(miles[1], interval)
                self.assertAlmostEqual(cps[-1].distance_m, self.timeline.distance_m)

    def test_segments_sum_to_route_length(self):
        cps = place_checkpoints(self.timeline, 25)
        self.assertAlmostEqual(sum(cp.segment_m for cp in cps), self.timeline.distance_m, places=3)

    def test_eta_includes_hos_stops(self):
        cps = place_checkpoints(self.timeline, 10)
        last = cps[-1]
        self.assertGreater(last.elapsed_s, last.driving_s + 10 * HOUR)


class AssessmentTests(SimpleTestCase):
    def test_weather_is_sampled_at_eta(self):
        timeline = build_timeline(LINE, None, 10 * HOUR, hos=False)
        cps = place_checkpoints(timeline, 50)
        # Calm for the first 5 hours, then a 50 mph wind everywhere.
        series = flat_series(48)
        series.wind = [5.0] * 5 + [50.0] * 43
        forecasts = {snap(cp.point): series for cp in cps}
        assess_checkpoints(cps, forecasts, DEPARTURE, load_lb=35_000)
        for cp in cps:
            expected = RiskLevel.LOW if cp.elapsed_s < 4 * HOUR else RiskLevel.NO_TRAVEL
            if 4 * HOUR <= cp.elapsed_s <= 5 * HOUR:
                continue  # interpolated ramp between hours
            with self.subTest(eta_h=cp.elapsed_s / HOUR):
                self.assertEqual(cp.level, expected)

    def test_missing_forecast_is_unknown(self):
        timeline = build_timeline(LINE, None, 10 * HOUR, hos=False)
        cps = place_checkpoints(timeline, 50)
        assess_checkpoints(cps, {}, DEPARTURE, load_lb=0)
        self.assertTrue(all(cp.level is None for cp in cps))


class SeriesSamplingTests(SimpleTestCase):
    def test_wind_interpolates_and_precip_uses_hour_in_progress(self):
        s = flat_series(4)
        s.wind = [10.0, 20.0, 30.0, 40.0]
        s.rain = [0.0, 0.3, 0.0, 0.0]  # 0.3 in fell between 00:00 and 01:00
        sample = s.sample(DEPARTURE.timestamp() + 0.5 * HOUR)
        self.assertAlmostEqual(sample.wind_mph, 15.0)
        self.assertAlmostEqual(sample.rain_in, 0.3)

    def test_out_of_range_returns_none(self):
        s = flat_series(4)
        self.assertIsNone(s.sample(DEPARTURE.timestamp() - 1))
        self.assertIsNone(s.sample(DEPARTURE.timestamp() + 3 * HOUR))
