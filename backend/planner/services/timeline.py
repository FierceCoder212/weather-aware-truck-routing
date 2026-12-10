"""Turns a routed polyline into a truck timeline: where the truck is at every moment.

Two corrections are applied on top of the routing engine's car-oriented durations:

* Truck speed cap - each segment takes at least `distance / max_speed`.
* Hours of service (FMCSA, property-carrying, simplified) - a 30 min break after
  8 h of driving and a 10 h off-duty rest after 11 h of driving.

The resulting `elapsed_s` (wall-clock seconds since departure) is what drives the
ETA used for each weather checkpoint.
"""

import math
from dataclasses import dataclass

from .geo import LatLon, METERS_PER_MILE, cumulative, haversine_m, interpolate, lerp, lerp_point

HOUR = 3600.0
DEFAULT_TRUCK_MAX_MPH = 65.0

HOS_SHIFT_DRIVE_S = 11 * HOUR
HOS_BREAK_AFTER_S = 8 * HOUR
HOS_BREAK_S = 0.5 * HOUR
HOS_REST_S = 10 * HOUR


def elapsed_for_driving(driving_s: float, hos: bool) -> float:
    """Wall-clock time needed to accumulate `driving_s` seconds of driving."""
    if not hos or driving_s <= 0:
        return max(0.0, driving_s)
    rests = math.ceil(driving_s / HOS_SHIFT_DRIVE_S) - 1  # completed 11 h shifts before this point
    in_shift = driving_s - rests * HOS_SHIFT_DRIVE_S  # 0 < in_shift <= 11 h
    elapsed = rests * (HOS_SHIFT_DRIVE_S + HOS_BREAK_S + HOS_REST_S) + in_shift
    if in_shift > HOS_BREAK_AFTER_S:
        elapsed += HOS_BREAK_S
    return elapsed


@dataclass(frozen=True)
class Stop:
    kind: str  # "break" | "rest"
    driving_s: float  # driving time at which the stop starts
    duration_s: float


def hos_stops(total_driving_s: float, hos: bool) -> list[Stop]:
    """Every mandated stop strictly before the destination is reached."""
    if not hos:
        return []
    stops: list[Stop] = []
    shift_start = 0.0
    while True:
        brk = shift_start + HOS_BREAK_AFTER_S
        if brk >= total_driving_s:
            break
        stops.append(Stop("break", brk, HOS_BREAK_S))
        rest = shift_start + HOS_SHIFT_DRIVE_S
        if rest >= total_driving_s:
            break
        stops.append(Stop("rest", rest, HOS_REST_S))
        shift_start = rest
    return stops


@dataclass
class Timeline:
    coords: list[LatLon]
    cum_m: list[float]  # distance from origin at each vertex
    cum_drive_s: list[float]  # driving seconds from origin at each vertex
    hos: bool

    @property
    def distance_m(self) -> float:
        return self.cum_m[-1]

    @property
    def driving_s(self) -> float:
        return self.cum_drive_s[-1]

    @property
    def elapsed_s(self) -> float:
        return elapsed_for_driving(self.driving_s, self.hos)

    def at_distance(self, meters: float) -> tuple[LatLon, float]:
        """Position and driving seconds at a distance along the route."""
        i, t = interpolate(self.cum_m, meters)
        return lerp_point(self.coords[i], self.coords[i + 1], t), lerp(self.cum_drive_s[i], self.cum_drive_s[i + 1], t)

    def at_driving(self, driving_s: float) -> tuple[LatLon, float]:
        """Position and distance (m) after `driving_s` seconds of driving."""
        i, t = interpolate(self.cum_drive_s, driving_s)
        return lerp_point(self.coords[i], self.coords[i + 1], t), lerp(self.cum_m[i], self.cum_m[i + 1], t)

    def stops(self) -> list[Stop]:
        return hos_stops(self.driving_s, self.hos)


def build_timeline(
    coords: list[LatLon],
    segment_durations_s: list[float] | None,
    total_duration_s: float,
    hos: bool,
    max_speed_mph: float = DEFAULT_TRUCK_MAX_MPH,
) -> Timeline:
    """Build cumulative distance/driving arrays for a polyline.

    `segment_durations_s` (one per consecutive coordinate pair) comes from the routing
    engine's annotations; if it is missing or misaligned the route's total duration is
    spread proportionally to segment length.
    """
    seg_m = [haversine_m(a, b) for a, b in zip(coords, coords[1:])]
    if segment_durations_s is None or len(segment_durations_s) != len(seg_m):
        total_m = sum(seg_m) or 1.0
        segment_durations_s = [total_duration_s * d / total_m for d in seg_m]

    max_mps = max_speed_mph * METERS_PER_MILE / HOUR
    seg_s = [max(dur, dist / max_mps) for dist, dur in zip(seg_m, segment_durations_s)]
    return Timeline(coords=coords, cum_m=cumulative(seg_m), cum_drive_s=cumulative(seg_s), hos=hos)
