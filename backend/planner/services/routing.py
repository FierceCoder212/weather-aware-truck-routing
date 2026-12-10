"""Route generation via OSRM.

OSRM's `alternatives` frequently returns fewer than three routes (often just one or
two). To always offer three genuinely different options we fall back to routing
through a "via" point offset perpendicular to the straight origin→destination line,
keeping only candidates that are geometrically distinct and not absurdly long.
"""

import logging
import math
from dataclasses import dataclass

from django.conf import settings

from .geo import LatLon, distance_to_polyline_m, haversine_m, simplify_indices
from .http import ExternalServiceError, get_json

logger = logging.getLogger(__name__)

TARGET_ROUTES = 3
# Perpendicular offsets of the via point, as a fraction of the straight-line distance.
VIA_OFFSETS = (0.12, -0.12, 0.22, -0.22, 0.35, -0.35)
MAX_DURATION_RATIO = 1.6  # discard alternatives much slower than the fastest route
MAX_SHARED_FRACTION = 0.8  # discard alternatives that mostly overlap an existing route
OVERLAP_RADIUS_M = 1500
OVERLAP_SAMPLES = 60


class RoutingError(ExternalServiceError):
    pass


@dataclass
class RawRoute:
    coords: list[LatLon]
    segment_durations_s: list[float]
    distance_m: float
    duration_s: float
    source: str  # "osrm-alternative" | "via-waypoint"


def _osrm_route(waypoints: list[LatLon], alternatives: bool) -> list[RawRoute]:
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in waypoints)
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}"
    params = {
        "alternatives": "3" if alternatives else "false",
        "overview": "full",
        "geometries": "geojson",
        "annotations": "duration,distance",
        "continue_straight": "true",
    }
    data = get_json(url, params, error_cls=RoutingError, service="OSRM")
    if data.get("code") != "Ok":
        raise RoutingError(f"No drivable route found ({data.get('code')}: {data.get('message', 'unknown')}).")

    routes = []
    for r in data["routes"]:
        coords = [(lat, lon) for lon, lat in r["geometry"]["coordinates"]]
        durations = [d for leg in r["legs"] for d in leg["annotation"]["duration"]]
        routes.append(
            RawRoute(
                coords=coords,
                segment_durations_s=durations,
                distance_m=r["distance"],
                duration_s=r["duration"],
                source="osrm-alternative" if len(waypoints) == 2 else "via-waypoint",
            )
        )
    return routes


def _via_point(origin: LatLon, destination: LatLon, fraction: float) -> LatLon:
    """Midpoint pushed sideways by `fraction` of the straight-line distance."""
    mid_lat = (origin[0] + destination[0]) / 2
    mid_lon = (origin[1] + destination[1]) / 2
    kx = math.cos(math.radians(mid_lat))
    dx = (destination[1] - origin[1]) * kx  # east-west in "degrees of latitude"
    dy = destination[0] - origin[0]
    length = math.hypot(dx, dy) or 1.0
    px, py = -dy / length, dx / length  # unit perpendicular (left of travel direction)
    offset_deg = fraction * haversine_m(origin, destination) / 111_320
    return mid_lat + py * offset_deg, mid_lon + px * offset_deg / kx


def _shared_fraction(candidate: RawRoute, existing: list[list[LatLon]]) -> float:
    """Largest fraction of the candidate lying within OVERLAP_RADIUS_M of any existing route."""
    step = max(1, len(candidate.coords) // OVERLAP_SAMPLES)
    samples = candidate.coords[::step]
    worst = 0.0
    for other in existing:
        near = sum(1 for p in samples if distance_to_polyline_m(p, other) <= OVERLAP_RADIUS_M)
        worst = max(worst, near / len(samples))
    return worst


def _thin(coords: list[LatLon]) -> list[LatLon]:
    return [coords[i] for i in simplify_indices(coords, 0.01)]


def fetch_routes(origin: LatLon, destination: LatLon) -> list[RawRoute]:
    """Return up to three distinct routes, fastest first."""
    routes = _osrm_route([origin, destination], alternatives=True)[:TARGET_ROUTES]
    fastest = min(r.duration_s for r in routes)
    thinned = [_thin(r.coords) for r in routes]

    for fraction in VIA_OFFSETS:
        if len(routes) >= TARGET_ROUTES:
            break
        via = _via_point(origin, destination, fraction)
        try:
            candidate = _osrm_route([origin, via, destination], alternatives=False)[0]
        except RoutingError as exc:
            logger.info("Via-point candidate %s rejected: %s", via, exc)
            continue
        if candidate.duration_s > fastest * MAX_DURATION_RATIO:
            continue
        if _shared_fraction(candidate, thinned) > MAX_SHARED_FRACTION:
            continue
        routes.append(candidate)
        thinned.append(_thin(candidate.coords))

    routes.sort(key=lambda r: r.duration_s)
    return routes
