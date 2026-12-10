"""Weather checkpoints along a route.

Checkpoints are placed every `interval` miles from the origin, plus one at the
destination. Each checkpoint "owns" the stretch of road halfway to its neighbours,
so the per-level mileage of a route always sums to its total length.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .geo import METERS_PER_MILE, LatLon
from .risk import RiskLevel, assess
from .timeline import Timeline, elapsed_for_driving
from .weather import Sample, Series, snap

ALLOWED_INTERVALS_MI = (10, 25, 50)


@dataclass
class Checkpoint:
    index: int
    distance_m: float
    point: LatLon
    driving_s: float
    elapsed_s: float
    segment_m: float  # length of road this checkpoint represents
    sample: Sample | None = None
    level: RiskLevel | None = None  # None when no forecast covers the ETA
    reasons: list[str] = field(default_factory=list)


def place_checkpoints(timeline: Timeline, interval_mi: float) -> list[Checkpoint]:
    step = interval_mi * METERS_PER_MILE
    total = timeline.distance_m
    distances = [i * step for i in range(int(total // step) + 1)]
    if total - distances[-1] > 1.0:
        distances.append(total)

    checkpoints = []
    for i, d in enumerate(distances):
        left = (d - distances[i - 1]) / 2 if i > 0 else 0.0
        right = (distances[i + 1] - d) / 2 if i < len(distances) - 1 else 0.0
        point, driving_s = timeline.at_distance(d)
        checkpoints.append(
            Checkpoint(
                index=i,
                distance_m=d,
                point=point,
                driving_s=driving_s,
                elapsed_s=elapsed_for_driving(driving_s, timeline.hos),
                segment_m=left + right,
            )
        )
    return checkpoints


def assess_checkpoints(
    checkpoints: list[Checkpoint], forecasts: dict[LatLon, Series], departure: datetime, load_lb: float
) -> None:
    """Fill in weather and risk for each checkpoint at its estimated arrival time."""
    for cp in checkpoints:
        eta = departure + timedelta(seconds=cp.elapsed_s)
        series = forecasts.get(snap(cp.point))
        cp.sample = series.sample(eta.timestamp()) if series else None
        if cp.sample is None:
            cp.level, cp.reasons = None, ["No forecast available for this time"]
            continue
        result = assess(cp.sample.wind_mph, cp.sample.rain_in, cp.sample.snow_in, load_lb)
        cp.level, cp.reasons = result.level, result.reasons
