"""Trip planning pipeline: routes → truck timeline → checkpoints → weather → risk → ranking."""

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import departure, heatmap, routing
from .checkpoints import Checkpoint, assess_checkpoints, place_checkpoints
from .geo import METERS_PER_MILE, LatLon, simplify_indices
from .recommendation import RouteScore, recommend, score_route
from .risk import thresholds_payload
from .timeline import Timeline, build_timeline, elapsed_for_driving
from .weather import fetch_forecasts

logger = logging.getLogger(__name__)

ROUTE_NAMES = ("Route A", "Route B", "Route C")
DISPLAY_TOLERANCE_DEG = 0.0004  # ~40 m: visually lossless at any useful zoom


@dataclass
class TripRequest:
    origin: LatLon
    origin_label: str
    destination: LatLon
    destination_label: str
    departure: datetime  # timezone-aware
    load_lb: float
    interval_mi: int
    hos: bool


def _display_geometry(timeline: Timeline) -> list[list[float]]:
    """Simplified polyline as [lat, lon, mile, elapsed_s] with HOS stops inserted.

    A stop appears as two vertices at the same place (arrival, departure) so the
    client can interpolate the truck's position at any time with a plain search.
    """
    vertices = [
        (timeline.cum_drive_s[i], 0, [*timeline.coords[i], timeline.cum_m[i], elapsed_for_driving(timeline.cum_drive_s[i], timeline.hos)])
        for i in simplify_indices(timeline.coords, DISPLAY_TOLERANCE_DEG)
    ]
    for stop in timeline.stops():
        point, dist = timeline.at_driving(stop.driving_s)
        arrive = elapsed_for_driving(stop.driving_s, timeline.hos)
        vertices.append((stop.driving_s, 1, [*point, dist, arrive]))
        vertices.append((stop.driving_s, 2, [*point, dist, arrive + stop.duration_s]))
    vertices.sort(key=lambda v: (v[0], v[1]))
    return [
        [round(lat, 5), round(lon, 5), round(meters / METERS_PER_MILE, 2), round(elapsed)]
        for _, _, (lat, lon, meters, elapsed) in vertices
    ]


def _checkpoint_payload(cp: Checkpoint, departure: datetime) -> dict:
    s = cp.sample
    return {
        "index": cp.index,
        "mile": round(cp.distance_m / METERS_PER_MILE, 1),
        "lat": round(cp.point[0], 5),
        "lon": round(cp.point[1], 5),
        "eta": (departure + timedelta(seconds=cp.elapsed_s)).isoformat(),
        "elapsed_s": round(cp.elapsed_s),
        "segment_mi": round(cp.segment_m / METERS_PER_MILE, 2),
        "level": int(cp.level) if cp.level is not None else None,
        "reasons": cp.reasons,
        "weather": None
        if s is None
        else {
            "wind_mph": round(s.wind_mph, 1),
            "gust_mph": round(s.gust_mph, 1) if s.gust_mph is not None else None,
            "rain_in": round(s.rain_in, 3),
            "snow_in": round(s.snow_in, 3),
        },
    }


def _stops_payload(timeline: Timeline, departure: datetime) -> list[dict]:
    out = []
    for stop in timeline.stops():
        point, dist = timeline.at_driving(stop.driving_s)
        arrive = elapsed_for_driving(stop.driving_s, timeline.hos)
        out.append(
            {
                "kind": stop.kind,
                "lat": round(point[0], 5),
                "lon": round(point[1], 5),
                "mile": round(dist / METERS_PER_MILE, 1),
                "start": (departure + timedelta(seconds=arrive)).isoformat(),
                "duration_s": stop.duration_s,
            }
        )
    return out


def _route_payload(
    name: str, raw: routing.RawRoute, timeline: Timeline, checkpoints: list[Checkpoint], score: RouteScore, req: TripRequest
) -> dict:
    return {
        "id": name[-1].lower(),
        "name": name,
        "source": raw.source,
        "distance_mi": round(timeline.distance_m / METERS_PER_MILE, 1),
        "driving_s": round(timeline.driving_s),
        "elapsed_s": round(timeline.elapsed_s),
        "arrival": (req.departure + timedelta(seconds=timeline.elapsed_s)).isoformat(),
        "geometry": _display_geometry(timeline),
        "stops": _stops_payload(timeline, req.departure),
        "checkpoints": [_checkpoint_payload(cp, req.departure) for cp in checkpoints],
        "score": {
            "miles_by_level": {k: round(v, 1) for k, v in score.miles_by_level.items()},
            "avg_risk": round(score.avg_risk, 3),
            "max_level": int(score.max_level) if score.max_level is not None else None,
        },
    }


def _advisor_payload(options: list[departure.DepartureOption], routes: list[dict], timelines: list[Timeline]) -> dict:
    def option(o: departure.DepartureOption) -> dict:
        return {
            "offset_h": o.offset_h,
            "departure": o.departure.isoformat(),
            "route_id": routes[o.route_index]["id"],
            "arrival": (o.departure + timedelta(seconds=timelines[o.route_index].elapsed_s)).isoformat(),
            "miles_by_level": {k: round(v, 1) for k, v in o.score.miles_by_level.items()},
            "avg_risk": round(o.score.avg_risk, 3),
            "max_level": int(o.score.max_level) if o.score.max_level is not None else None,
        }

    suggestion = departure.suggest(options)
    return {
        "step_hours": departure.STEP_HOURS,
        "options": [option(o) for o in options],
        "suggestion": option(suggestion) if suggestion else None,
    }


def plan_trip(req: TripRequest) -> dict:
    started = time.perf_counter()
    raw_routes = routing.fetch_routes(req.origin, req.destination)
    names = list(ROUTE_NAMES[: len(raw_routes)])
    timelines = [build_timeline(r.coords, r.segment_durations_s, r.duration_s, req.hos) for r in raw_routes]
    checkpoints = [place_checkpoints(t, req.interval_mi) for t in timelines]
    grid = heatmap.build_grid([[t.coords[i] for i in simplify_indices(t.coords, 0.01)] for t in timelines])

    # One batched forecast fetch covers every checkpoint and every heatmap cell.
    # The window also covers the departure advisor's later start times.
    longest = max(t.elapsed_s for t in timelines)
    horizon = max(longest + departure.SWEEP_HOURS * 3600, heatmap.FORECAST_HOURS * 3600)
    points = [cp.point for cps in checkpoints for cp in cps] + [p for _, p in grid.cells]
    forecasts = fetch_forecasts(points, req.departure, req.departure + timedelta(seconds=horizon))

    for cps in checkpoints:
        assess_checkpoints(cps, forecasts, req.departure, req.load_lb)
    scores = [score_route(cps, t.elapsed_s) for cps, t in zip(checkpoints, timelines)]
    best, order, reasons = recommend(scores, names)
    options = departure.sweep(checkpoints, [t.elapsed_s for t in timelines], forecasts, req.departure, req.load_lb)

    routes = [
        _route_payload(names[i], raw_routes[i], timelines[i], checkpoints[i], scores[i], req)
        for i in range(len(raw_routes))
    ]
    for rank, i in enumerate(order, start=1):
        routes[i]["rank"] = rank

    logger.info(
        "Planned %d routes, %d forecast points in %.1fs", len(routes), len(set(points)), time.perf_counter() - started
    )
    return {
        "request": {
            "origin": {"label": req.origin_label, "lat": req.origin[0], "lon": req.origin[1]},
            "destination": {"label": req.destination_label, "lat": req.destination[0], "lon": req.destination[1]},
            "departure": req.departure.isoformat(),
            "load_lb": req.load_lb,
            "interval_mi": req.interval_mi,
            "hos": req.hos,
        },
        "thresholds": thresholds_payload(),
        "routes": routes,
        "recommendation": {"route_id": routes[best]["id"], "reasons": reasons},
        "departure_advisor": _advisor_payload(options, routes, timelines),
        "heatmap": heatmap.heatmap_payload(grid, forecasts, req.departure, req.load_lb),
    }
