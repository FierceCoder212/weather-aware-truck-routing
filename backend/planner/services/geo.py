"""Small, dependency-free geometry helpers. Coordinates are (lat, lon) in degrees."""

import math
from bisect import bisect_left

EARTH_RADIUS_M = 6_371_008.8
METERS_PER_MILE = 1609.344

LatLon = tuple[float, float]


def haversine_m(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def cumulative(values: list[float]) -> list[float]:
    """Prefix sums starting at 0 (len(values) + 1 entries)."""
    out = [0.0]
    for v in values:
        out.append(out[-1] + v)
    return out


def interpolate(cum: list[float], target: float) -> tuple[int, float]:
    """Locate `target` on a monotonic cumulative array.

    Returns (i, t) such that target == cum[i] + t * (cum[i+1] - cum[i]).
    """
    if target <= cum[0]:
        return 0, 0.0
    if target >= cum[-1]:
        return len(cum) - 2, 1.0
    i = max(0, bisect_left(cum, target) - 1)
    span = cum[i + 1] - cum[i]
    return i, (target - cum[i]) / span if span > 0 else 0.0


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_point(a: LatLon, b: LatLon, t: float) -> LatLon:
    return lerp(a[0], b[0], t), lerp(a[1], b[1], t)


def simplify_indices(points: list[LatLon], tolerance_deg: float) -> list[int]:
    """Ramer–Douglas–Peucker (iterative). Returns the indices of points to keep."""
    n = len(points)
    if n < 3:
        return list(range(n))
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_deg * tolerance_deg
    while stack:
        start, end = stack.pop()
        (ay, ax), (by, bx) = points[start], points[end]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        max_d2, max_i = -1.0, -1
        for i in range(start + 1, end):
            py, px = points[i]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d2 = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d2 > max_d2:
                max_d2, max_i = d2, i
        if max_d2 > tol2:
            keep[max_i] = True
            stack.append((start, max_i))
            stack.append((max_i, end))
    return [i for i, k in enumerate(keep) if k]


# --- Web Mercator (used so the heatmap grid lines up with the map's pixel space) ---

MAX_MERCATOR_LAT = 85.05112878


def lat_to_merc_y(lat: float) -> float:
    lat = max(-MAX_MERCATOR_LAT, min(MAX_MERCATOR_LAT, lat))
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def merc_y_to_lat(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(y)) - math.pi / 2)


def distance_to_polyline_m(p: LatLon, line: list[LatLon]) -> float:
    """Approximate distance from a point to a polyline (equirectangular around `p`)."""
    kx = math.cos(math.radians(p[0])) * 111_320
    ky = 110_574
    best = math.inf
    for a, b in zip(line, line[1:]):
        ax, ay = (a[1] - p[1]) * kx, (a[0] - p[0]) * ky
        bx, by = (b[1] - p[1]) * kx, (b[0] - p[0]) * ky
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        t = 0.0 if seg2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / seg2))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best
