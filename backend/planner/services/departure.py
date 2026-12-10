"""Departure-time advisor.

Re-scores every route as if the truck left later (every STEP_HOURS up to
SWEEP_HOURS), reusing the forecasts already fetched for the plan, so it costs no
extra API calls. A later departure is suggested only when it reduces the weather
exposure that matters (No Travel, Severe or High miles), never merely the average.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from .checkpoints import Checkpoint, assess_checkpoints
from .geo import LatLon
from .recommendation import RouteScore, score_route
from .weather import Series

SWEEP_HOURS = 24
STEP_HOURS = 2


@dataclass
class DepartureOption:
    offset_h: int
    departure: datetime
    route_index: int  # best route for this departure
    score: RouteScore

    def exposure(self) -> tuple:
        """The ranking criteria that justify waiting: No Travel, Severe, High miles."""
        return self.score.rank_key()[:4]


def sweep(
    checkpoint_sets: list[list[Checkpoint]],
    elapsed_s: list[float],
    forecasts: dict[LatLon, Series],
    departure: datetime,
    load_lb: float,
) -> list[DepartureOption]:
    options = []
    for offset in range(0, SWEEP_HOURS + 1, STEP_HOURS):
        start = departure + timedelta(hours=offset)
        scores = []
        for checkpoints, elapsed in zip(checkpoint_sets, elapsed_s):
            trial = [replace(cp, reasons=[]) for cp in checkpoints]
            assess_checkpoints(trial, forecasts, start, load_lb)
            scores.append(score_route(trial, elapsed))
        best = min(range(len(scores)), key=lambda i: scores[i].rank_key())
        options.append(DepartureOption(offset, start, best, scores[best]))
    return options


def suggest(options: list[DepartureOption]) -> DepartureOption | None:
    """Earliest departure with the least exposure, if it beats leaving now."""
    now = options[0]
    best = min(options, key=lambda o: (o.exposure(), o.offset_h))
    return best if best.exposure() < now.exposure() else None
