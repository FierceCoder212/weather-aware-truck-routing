"""Route scoring and recommendation.

Routes are ranked lexicographically, exactly in the order the brief specifies:

    0. Any No Travel exposure ranks last (a route you may not drive is never "best")
    1. Fewest Severe miles
    2. Fewest High miles
    3. Lowest average risk (distance-weighted, Low=0 … No Travel=4)
    4. Shortest travel time (including HOS stops when enabled)

Miles are compared rounded to whole miles and average risk to 0.01, so noise far
below the checkpoint spacing cannot decide the outcome on its own.
"""

from dataclasses import dataclass

from .checkpoints import Checkpoint
from .geo import METERS_PER_MILE
from .risk import RiskLevel


@dataclass
class RouteScore:
    miles_by_level: dict[str, float]  # keys: RiskLevel.key values plus "unknown"
    avg_risk: float
    max_level: RiskLevel | None
    elapsed_s: float

    @property
    def no_travel_mi(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL.key]

    @property
    def severe_mi(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE.key]

    @property
    def high_mi(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH.key]

    def rank_key(self) -> tuple:
        return (
            self.no_travel_mi > 0,
            round(self.no_travel_mi),
            round(self.severe_mi),
            round(self.high_mi),
            round(self.avg_risk, 2),
            self.elapsed_s,
        )


def score_route(checkpoints: list[Checkpoint], elapsed_s: float) -> RouteScore:
    miles = {level.key: 0.0 for level in RiskLevel} | {"unknown": 0.0}
    weighted, known_mi = 0.0, 0.0
    for cp in checkpoints:
        seg_mi = cp.segment_m / METERS_PER_MILE
        if cp.level is None:
            miles["unknown"] += seg_mi
            continue
        miles[cp.level.key] += seg_mi
        weighted += int(cp.level) * seg_mi
        known_mi += seg_mi
    levels = [cp.level for cp in checkpoints if cp.level is not None]
    return RouteScore(
        miles_by_level=miles,
        avg_risk=weighted / known_mi if known_mi else 0.0,
        max_level=max(levels) if levels else None,
        elapsed_s=elapsed_s,
    )


def _hours(seconds: float) -> str:
    h, m = divmod(round(seconds / 60), 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def _compare(best: RouteScore, other: RouteScore, other_name: str) -> str:
    """Explain the first ranking criterion on which `best` beats `other`."""
    a, b = best.rank_key(), other.rank_key()
    if a[0] != b[0] or a[1] != b[1]:
        return f"avoids No Travel conditions that {other_name} hits ({other.no_travel_mi:.0f} mi)"
    if a[2] != b[2]:
        return f"fewer Severe miles than {other_name} ({best.severe_mi:.0f} vs {other.severe_mi:.0f} mi)"
    if a[3] != b[3]:
        return f"fewer High-risk miles than {other_name} ({best.high_mi:.0f} vs {other.high_mi:.0f} mi)"
    if a[4] != b[4]:
        return f"lower average risk than {other_name} ({best.avg_risk:.2f} vs {other.avg_risk:.2f})"
    if a[5] != b[5]:
        saved = other.elapsed_s - best.elapsed_s
        return f"same weather exposure as {other_name} but {_hours(saved)} faster"
    return f"identical to {other_name} on every criterion"


def recommend(scores: list[RouteScore], names: list[str]) -> tuple[int, list[int], list[str]]:
    """Return (best index, ranking order, human-readable reasons)."""
    order = sorted(range(len(scores)), key=lambda i: scores[i].rank_key())
    best = order[0]
    reasons = [_compare(scores[best], scores[i], names[i]) for i in order[1:]]
    if scores[best].no_travel_mi > 0:
        reasons.insert(
            0, "Every route crosses No Travel conditions at this departure time — consider delaying the trip."
        )
    return best, order, reasons
