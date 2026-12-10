from django.test import SimpleTestCase

from planner.services.geo import METERS_PER_MILE, haversine_m
from planner.services.timeline import HOUR, build_timeline, elapsed_for_driving, hos_stops

# ~69 miles per degree of latitude along a meridian.
LINE = [(30.0 + i * 0.1, -95.0) for i in range(101)]


class HosTests(SimpleTestCase):
    def test_without_hos_elapsed_equals_driving(self):
        self.assertEqual(elapsed_for_driving(20 * HOUR, hos=False), 20 * HOUR)

    def test_break_after_eight_hours(self):
        self.assertEqual(elapsed_for_driving(8 * HOUR, hos=True), 8 * HOUR)
        self.assertEqual(elapsed_for_driving(9 * HOUR, hos=True), 9.5 * HOUR)

    def test_rest_after_eleven_hours(self):
        self.assertEqual(elapsed_for_driving(11 * HOUR, hos=True), 11.5 * HOUR)
        # 11 h drive + 0.5 h break + 10 h rest, then 1 h more driving
        self.assertEqual(elapsed_for_driving(12 * HOUR, hos=True), 22.5 * HOUR)

    def test_stops_sequence(self):
        stops = hos_stops(23 * HOUR, hos=True)
        self.assertEqual([s.kind for s in stops], ["break", "rest", "break", "rest"])
        self.assertEqual([s.driving_s / HOUR for s in stops], [8, 11, 19, 22])

    def test_no_stop_exactly_at_arrival(self):
        self.assertEqual(hos_stops(8 * HOUR, hos=True), [])
        self.assertEqual([s.kind for s in hos_stops(11 * HOUR, hos=True)], ["break"])


class TimelineTests(SimpleTestCase):
    def test_speed_cap_applies(self):
        dist_m = haversine_m(LINE[0], LINE[-1])
        # Engine claims 100 mph; the truck is capped at 65 mph.
        fast = dist_m / (100 * METERS_PER_MILE / HOUR)
        timeline = build_timeline(LINE, None, fast, hos=False, max_speed_mph=65)
        self.assertAlmostEqual(timeline.driving_s, dist_m / (65 * METERS_PER_MILE / HOUR), delta=1)

    def test_slower_engine_durations_are_kept(self):
        dist_m = haversine_m(LINE[0], LINE[-1])
        slow = dist_m / (40 * METERS_PER_MILE / HOUR)
        timeline = build_timeline(LINE, None, slow, hos=False)
        self.assertAlmostEqual(timeline.driving_s, slow, delta=1)

    def test_position_lookup_round_trips(self):
        timeline = build_timeline(LINE, None, 10 * HOUR, hos=False)
        point, driving = timeline.at_distance(timeline.distance_m / 2)
        self.assertAlmostEqual(driving, timeline.driving_s / 2, delta=1)
        self.assertAlmostEqual(point[0], 35.0, places=2)
