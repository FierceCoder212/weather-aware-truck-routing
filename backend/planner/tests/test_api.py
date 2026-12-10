from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from planner.services import routing
from planner.services.heatmap import MAX_CELLS, build_grid
from planner.services.weather import Series

ORIGIN = {"label": "A", "lat": 30.0, "lon": -95.0}
DEST = {"label": "B", "lat": 33.0, "lon": -95.0}
LINE = [(30.0 + i * 0.03, -95.0) for i in range(101)]


def fake_routes(origin, destination):
    shifted = [(lat, lon + 0.3) for lat, lon in LINE]
    return [
        routing.RawRoute(LINE, [60.0] * 100, 330_000, 6000, "osrm-alternative"),
        routing.RawRoute(shifted, [70.0] * 100, 335_000, 7000, "via-waypoint"),
    ]


def fake_forecasts(points, start, end):
    """Calm everywhere except a 40 mph wind east of -94.85° (the second route)."""
    hours = 72
    out = {}
    for lat, lon in points:
        key = (round(round(lat / 0.1) * 0.1, 4), round(round(lon / 0.1) * 0.1, 4))
        wind = 40.0 if lon > -94.85 else 5.0
        out[key] = Series(start.timestamp() - 1800, [wind] * hours, [None] * hours, [0.0] * hours, [0.0] * hours)
    return out


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()
        self.payload = {
            "origin": ORIGIN,
            "destination": DEST,
            "departure": (timezone.now() + timedelta(hours=2)).isoformat(),
            "load_lb": 45_000,
            "interval_mi": 10,
            "hos": True,
        }

    @mock.patch("planner.services.planner.fetch_forecasts", side_effect=fake_forecasts)
    @mock.patch("planner.services.routing.fetch_routes", side_effect=fake_routes)
    def test_plan_ranks_routes_by_risk(self, *_):
        response = self.client.post("/api/plan", self.payload, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(len(body["routes"]), 2)
        self.assertEqual(body["recommendation"]["route_id"], "a")
        windy = body["routes"][1]
        # 40 mph with a 45,000 lb load is escalated to Severe by the load rule.
        self.assertGreater(windy["score"]["miles_by_level"]["severe"], 0)
        self.assertEqual(len(body["heatmap"]["times"]), 49)
        self.assertEqual(len(body["heatmap"]["values"]["risk"][0]), len(body["heatmap"]["cells"]))

    def test_rejects_past_departure(self):
        self.payload["departure"] = (timezone.now() - timedelta(days=1)).isoformat()
        response = self.client.post("/api/plan", self.payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("departure", response.json())

    def test_rejects_unsupported_interval(self):
        self.payload["interval_mi"] = 15
        self.assertEqual(self.client.post("/api/plan", self.payload, format="json").status_code, 400)

    @mock.patch("planner.services.routing.fetch_routes", side_effect=routing.RoutingError("No drivable route"))
    def test_upstream_failure_is_502_with_message(self, _):
        response = self.client.post("/api/plan", self.payload, format="json")
        self.assertEqual(response.status_code, 502)
        self.assertIn("No drivable route", response.json()["detail"])


class HeatmapGridTests(SimpleTestCase):
    def test_grid_respects_budget_for_long_trips(self):
        cross_country = [(34.05 + i * 0.065, -118.24 + i * 0.44) for i in range(101)]  # LA → NYC-ish
        grid = build_grid([cross_country])
        self.assertLessEqual(len(grid.cells), MAX_CELLS)
        self.assertGreater(len(grid.cells), MAX_CELLS // 3)

    def test_cells_lie_inside_bounds(self):
        grid = build_grid([LINE])
        (south, west), (north, east) = grid.bounds
        for _, (lat, lon) in grid.cells:
            self.assertTrue(south <= lat <= north and west <= lon <= east)
