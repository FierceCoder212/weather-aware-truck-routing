from datetime import datetime, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from planner.services import hotspots
from planner.services.checkpoints import place_checkpoints
from planner.services.departure import STEP_HOURS, suggest, sweep
from planner.services.risk import RiskLevel
from planner.services.timeline import HOUR, build_timeline
from planner.services.weather import Series, snap

DEPARTURE = datetime(2030, 1, 1, 0, 0, tzinfo=timezone.utc)
LINE = [(30.0 + i * 0.05, -95.0) for i in range(61)]  # ~200 miles


def storm_until(hour: int, hours: int = 96) -> Series:
    """60 mph wind (No Travel) until `hour`, calm afterwards."""
    wind = [60.0] * hour + [5.0] * (hours - hour)
    return Series(DEPARTURE.timestamp(), wind, [None] * hours, [0.0] * hours, [0.0] * hours)


class DepartureAdvisorTests(SimpleTestCase):
    def setUp(self):
        timeline = build_timeline(LINE, None, 4 * HOUR, hos=False)
        self.checkpoints = [place_checkpoints(timeline, 25)]
        self.elapsed = [timeline.elapsed_s]

    def run_sweep(self, series: Series):
        forecasts = {snap(cp.point): series for cp in self.checkpoints[0]}
        return sweep(self.checkpoints, self.elapsed, forecasts, DEPARTURE, load_lb=20_000)

    def test_suggests_earliest_departure_after_storm(self):
        options = self.run_sweep(storm_until(6))
        self.assertGreater(options[0].score.no_travel_mi, 0)
        best = suggest(options)
        self.assertIsNotNone(best)
        self.assertEqual(best.offset_h, 6)  # first 2-hour slot with the storm gone
        self.assertEqual(best.score.max_level, RiskLevel.LOW)

    def test_no_suggestion_when_leaving_now_is_already_best(self):
        self.assertIsNone(suggest(self.run_sweep(storm_until(0))))

    def test_does_not_mutate_original_checkpoints(self):
        self.run_sweep(storm_until(6))
        self.assertTrue(all(cp.level is None for cp in self.checkpoints[0]))

    def test_sweep_covers_24_hours(self):
        options = self.run_sweep(storm_until(0))
        self.assertEqual([o.offset_h for o in options], list(range(0, 25, STEP_HOURS)))


class HotspotTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_trip_passes_through_worst_city(self):
        def fake(points, start, end):
            out = {}
            for lat, lon in points:
                windy = snap((lat, lon)) == snap((39.100, -94.579))  # Kansas City
                wind = 58.0 if windy else 5.0
                out[snap((lat, lon))] = Series(start.timestamp(), [wind] * 48, [None] * 48, [0.0] * 48, [0.0] * 48)
            return out

        with mock.patch.object(hotspots, "fetch_forecasts", side_effect=fake):
            trip = hotspots.find_hotspot_trip()
        self.assertEqual(trip["hotspot"]["label"], "Kansas City, MO")
        self.assertEqual(trip["hotspot"]["level"], RiskLevel.NO_TRAVEL)
        o, d = trip["origin"], trip["destination"]
        # Kansas City lies between the two ends.
        self.assertTrue(min(o["lon"], d["lon"]) < -94.6 < max(o["lon"], d["lon"]) or min(o["lat"], d["lat"]) < 39.1 < max(o["lat"], d["lat"]))
