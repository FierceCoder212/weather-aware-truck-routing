from django.test import SimpleTestCase

from planner.services.recommendation import RouteScore, recommend
from planner.services.risk import RiskLevel


def score(severe=0.0, high=0.0, no_travel=0.0, avg=0.0, hours=10.0) -> RouteScore:
    miles = {level.key: 0.0 for level in RiskLevel} | {"unknown": 0.0}
    miles.update({"severe": severe, "high": high, "no_travel": no_travel})
    return RouteScore(miles_by_level=miles, avg_risk=avg, max_level=RiskLevel.LOW, elapsed_s=hours * 3600)


NAMES = ["Route A", "Route B", "Route C"]


class RecommendationTests(SimpleTestCase):
    def test_fewest_severe_miles_wins_over_speed(self):
        best, _, reasons = recommend([score(severe=40, hours=8), score(severe=0, high=200, hours=12)], NAMES[:2])
        self.assertEqual(best, 1)
        self.assertIn("Severe", reasons[0])

    def test_high_miles_break_severe_tie(self):
        best, _, _ = recommend([score(severe=10, high=90), score(severe=10, high=30)], NAMES[:2])
        self.assertEqual(best, 1)

    def test_average_risk_breaks_high_tie(self):
        best, _, _ = recommend([score(high=20, avg=0.8), score(high=20, avg=0.4)], NAMES[:2])
        self.assertEqual(best, 1)

    def test_travel_time_is_last_tiebreaker(self):
        best, order, reasons = recommend([score(hours=12), score(hours=10), score(hours=11)], NAMES)
        self.assertEqual(best, 1)
        self.assertEqual(order, [1, 2, 0])
        self.assertIn("faster", reasons[0])

    def test_no_travel_ranks_last_even_with_zero_severe(self):
        best, order, _ = recommend([score(no_travel=5, hours=6), score(severe=100, hours=14)], NAMES[:2])
        self.assertEqual(best, 1)
        self.assertEqual(order, [1, 0])

    def test_warns_when_every_route_is_blocked(self):
        _, _, reasons = recommend([score(no_travel=5), score(no_travel=9)], NAMES[:2])
        self.assertIn("delaying", reasons[0])

    def test_sub_mile_differences_do_not_override_later_criteria(self):
        best, _, _ = recommend([score(severe=10.2, hours=8), score(severe=10.0, hours=12)], NAMES[:2])
        self.assertEqual(best, 0)
