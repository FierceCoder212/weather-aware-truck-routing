"""Find a real trip that passes through the worst forecast weather right now.

Used by the "Worst weather now" preset so the risk rules can be demonstrated on
live data even when most of the country is calm. One batched forecast call for a
fixed list of freight hubs, cached for an hour.
"""

import math
from datetime import datetime, timedelta, timezone

from django.core.cache import cache

from .geo import METERS_PER_MILE, haversine_m
from .risk import assess
from .weather import fetch_forecasts, snap

CACHE_KEY = "hotspot:v1"
CACHE_SECONDS = 3600
LOOKAHEAD_H = (2, 36)  # forecast window searched, hours from now
LEG_MILES = (120, 450)  # distance from the hotspot to each trip end
REFERENCE_LOAD_LB = 42_000

CITIES: list[tuple[str, float, float]] = [
    ("Seattle, WA", 47.606, -122.332), ("Portland, OR", 45.515, -122.679), ("Boise, ID", 43.615, -116.202),
    ("Spokane, WA", 47.659, -117.426), ("Sacramento, CA", 38.582, -121.494), ("San Francisco, CA", 37.775, -122.419),
    ("Reno, NV", 39.530, -119.814), ("Los Angeles, CA", 34.052, -118.244), ("Las Vegas, NV", 36.170, -115.140),
    ("Phoenix, AZ", 33.448, -112.074), ("Flagstaff, AZ", 35.198, -111.651), ("Salt Lake City, UT", 40.761, -111.891),
    ("Albuquerque, NM", 35.084, -106.651), ("El Paso, TX", 31.762, -106.485), ("Denver, CO", 39.739, -104.990),
    ("Cheyenne, WY", 41.140, -104.820), ("Casper, WY", 42.867, -106.313), ("Billings, MT", 45.783, -108.500),
    ("Great Falls, MT", 47.500, -111.300), ("Rapid City, SD", 44.080, -103.231), ("Bismarck, ND", 46.808, -100.784),
    ("Fargo, ND", 46.877, -96.790), ("Sioux Falls, SD", 43.545, -96.731), ("Omaha, NE", 41.257, -95.935),
    ("North Platte, NE", 41.124, -100.765), ("Wichita, KS", 37.687, -97.330), ("Amarillo, TX", 35.222, -101.831),
    ("Oklahoma City, OK", 35.468, -97.516), ("Dallas, TX", 32.777, -96.797), ("Austin, TX", 30.267, -97.743),
    ("Houston, TX", 29.760, -95.370), ("San Antonio, TX", 29.424, -98.494), ("Minneapolis, MN", 44.978, -93.265),
    ("Des Moines, IA", 41.587, -93.625), ("Kansas City, MO", 39.100, -94.579), ("St. Louis, MO", 38.627, -90.199),
    ("Little Rock, AR", 34.746, -92.290), ("Shreveport, LA", 32.525, -93.750), ("New Orleans, LA", 29.951, -90.072),
    ("Memphis, TN", 35.150, -90.049), ("Jackson, MS", 32.299, -90.185), ("Milwaukee, WI", 43.039, -87.906),
    ("Chicago, IL", 41.878, -87.630), ("Indianapolis, IN", 39.768, -86.158), ("Nashville, TN", 36.163, -86.781),
    ("Birmingham, AL", 33.519, -86.810), ("Atlanta, GA", 33.749, -84.388), ("Detroit, MI", 42.331, -83.046),
    ("Columbus, OH", 39.961, -82.999), ("Louisville, KY", 38.253, -85.759), ("Knoxville, TN", 35.961, -83.921),
    ("Charlotte, NC", 35.227, -80.843), ("Jacksonville, FL", 30.332, -81.656), ("Orlando, FL", 28.538, -81.379),
    ("Pittsburgh, PA", 40.441, -79.996), ("Buffalo, NY", 42.886, -78.878), ("Richmond, VA", 37.541, -77.436),
    ("Washington, DC", 38.907, -77.037), ("Philadelphia, PA", 39.953, -75.165), ("New York, NY", 40.713, -74.006),
    ("Albany, NY", 42.653, -73.756), ("Boston, MA", 42.360, -71.059), ("Portland, ME", 43.659, -70.257),
]


def _severity(wind: float, rain: float, snow: float) -> float:
    """Risk level plus a continuous tiebreak so 'worst' is well defined among equals."""
    level = int(assess(wind, rain, snow, REFERENCE_LOAD_LB).level)
    return level + min(0.99, wind / 110 + rain + snow / 6)


def _bearing_gap(hub: tuple, a: tuple, b: tuple) -> float:
    """Angle a-hub-b in degrees (180 = hub lies straight between a and b)."""
    kx = math.cos(math.radians(hub[1]))
    ax, ay = (a[2] - hub[2]) * kx, a[1] - hub[1]
    bx, by = (b[2] - hub[2]) * kx, b[1] - hub[1]
    cos = (ax * bx + ay * by) / (math.hypot(ax, ay) * math.hypot(bx, by))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def _miles(a: tuple, b: tuple) -> float:
    return haversine_m((a[1], a[2]), (b[1], b[2])) / METERS_PER_MILE


def find_hotspot_trip() -> dict:
    if (hit := cache.get(CACHE_KEY)) is not None:
        return hit

    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    forecasts = fetch_forecasts([(c[1], c[2]) for c in CITIES], now, now + timedelta(hours=LOOKAHEAD_H[1]))

    worst = None  # (severity, city, hour, sample)
    for city in CITIES:
        series = forecasts.get(snap((city[1], city[2])))
        if not series:
            continue
        for h in range(*LOOKAHEAD_H):
            sample = series.sample((now + timedelta(hours=h)).timestamp())
            if sample is None:
                continue
            sev = _severity(sample.wind_mph, sample.rain_in, sample.snow_in)
            if worst is None or sev > worst[0]:
                worst = (sev, city, h, sample)
    if worst is None:
        raise LookupError("No forecast data available.")

    _, hub, hour, sample = worst
    nearby = [c for c in CITIES if c is not hub and LEG_MILES[0] <= _miles(hub, c) <= LEG_MILES[1]]
    pairs = [(a, b) for i, a in enumerate(nearby) for b in nearby[i + 1 :]]
    if not pairs:
        raise LookupError("No suitable trip around the hotspot.")
    a, b = max(pairs, key=lambda p: _bearing_gap(hub, *p) - abs(_miles(hub, p[0]) - _miles(hub, p[1])) / 50)

    # Leave so the truck reaches the hotspot around its worst hour (assume ~50 mph average).
    lead_h = _miles(a, hub) / 50
    departure = max(now + timedelta(minutes=30), now + timedelta(hours=hour - lead_h))
    departure = departure.replace(minute=departure.minute // 15 * 15, second=0, microsecond=0)
    result = {
        "origin": {"label": a[0], "lat": a[1], "lon": a[2]},
        "destination": {"label": b[0], "lat": b[1], "lon": b[2]},
        "departure": departure.isoformat(),
        "hotspot": {
            "label": hub[0],
            "time": (now + timedelta(hours=hour)).isoformat(),
            "level": int(assess(sample.wind_mph, sample.rain_in, sample.snow_in, REFERENCE_LOAD_LB).level),
            "wind_mph": round(sample.wind_mph, 1),
            "rain_in": round(sample.rain_in, 2),
            "snow_in": round(sample.snow_in, 2),
        },
    }
    cache.set(CACHE_KEY, result, CACHE_SECONDS)
    return result
