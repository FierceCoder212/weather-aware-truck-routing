"""Hourly forecasts from Open-Meteo, batched and cached.

* Locations are snapped to a 0.1° grid (~11 km, about the resolution of the
  underlying models) so nearby checkpoints, overlapping routes and heatmap cells
  share one forecast and one cache entry.
* Up to BATCH_SIZE locations are fetched per HTTP request; batches run in parallel.
* Units are requested directly in mph and inches.

Sampling at a timestamp:
* wind is an instantaneous value, so it is interpolated linearly between hours;
* rain/snow are accumulations over the *preceding* hour, so a truck passing at
  10:20 is exposed to the bucket labelled 11:00 (10:00–11:00).
"""

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from .geo import LatLon
from .http import ExternalServiceError, get_json

GRID_DEG = 0.1
BATCH_SIZE = 100
MAX_WORKERS = 4
MAX_FORECAST_DAYS = 16
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"


class WeatherError(ExternalServiceError):
    pass


@dataclass(frozen=True)
class Sample:
    wind_mph: float
    gust_mph: float | None
    rain_in: float
    snow_in: float


@dataclass
class Series:
    t0: float  # epoch seconds of the first hourly value
    wind: list[float | None]
    gust: list[float | None]
    rain: list[float | None]  # rain + showers, inches over the preceding hour
    snow: list[float | None]  # inches over the preceding hour

    def sample(self, ts: float) -> Sample | None:
        pos = (ts - self.t0) / 3600
        lo = math.floor(pos)
        bucket = lo + 1
        if lo < 0 or bucket >= len(self.wind):
            return None
        w0, w1 = self.wind[lo], self.wind[lo + 1]
        rain, snow = self.rain[bucket], self.snow[bucket]
        if w0 is None or w1 is None or rain is None or snow is None:
            return None
        frac = pos - lo
        g0, g1 = self.gust[lo], self.gust[lo + 1]
        gust = g0 + (g1 - g0) * frac if g0 is not None and g1 is not None else None
        return Sample(wind_mph=w0 + (w1 - w0) * frac, gust_mph=gust, rain_in=rain, snow_in=snow)


def snap(point: LatLon) -> LatLon:
    return round(round(point[0] / GRID_DEG) * GRID_DEG, 4), round(round(point[1] / GRID_DEG) * GRID_DEG, 4)


def forecast_window(start: datetime, end: datetime) -> tuple[date, date]:
    """UTC dates to request; raises if the trip extends past the forecast horizon."""
    today = datetime.now(timezone.utc).date()
    first = start.astimezone(timezone.utc).date()
    last = (end + timedelta(hours=2)).astimezone(timezone.utc).date()
    if last > today + timedelta(days=MAX_FORECAST_DAYS - 1):
        raise WeatherError("Trip extends beyond the 16-day forecast horizon. Choose an earlier departure.")
    return max(first, today - timedelta(days=1)), last


def _cache_key(point: LatLon, window: tuple[date, date]) -> str:
    return f"wx:{point[0]:.1f}:{point[1]:.1f}:{window[0]}:{window[1]}"


def _parse(item: dict) -> Series:
    hourly = item["hourly"]
    t0 = datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=timezone.utc).timestamp()
    rain = [
        None if r is None or s is None else r + s for r, s in zip(hourly["rain"], hourly["showers"])
    ]
    return Series(
        t0=t0,
        wind=hourly["wind_speed_10m"],
        gust=hourly["wind_gusts_10m"],
        rain=rain,
        snow=hourly["snowfall"],
    )


def _fetch_batch(points: list[LatLon], window: tuple[date, date]) -> list[Series]:
    params = {
        "latitude": ",".join(f"{p[0]:.1f}" for p in points),
        "longitude": ",".join(f"{p[1]:.1f}" for p in points),
        "hourly": HOURLY_VARS,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_date": window[0].isoformat(),
        "end_date": window[1].isoformat(),
    }
    data = get_json(settings.OPEN_METEO_BASE_URL, params, error_cls=WeatherError, service="Open-Meteo")
    items = data if isinstance(data, list) else [data]
    if len(items) != len(points):
        raise WeatherError("Open-Meteo returned an unexpected number of locations.")
    return [_parse(item) for item in items]


def fetch_forecasts(points: list[LatLon], start: datetime, end: datetime) -> dict[LatLon, Series]:
    """Forecast series for every (snapped) point covering [start, end]."""
    window = forecast_window(start, end)
    unique = list(dict.fromkeys(snap(p) for p in points))

    keys = {p: _cache_key(p, window) for p in unique}
    cached = cache.get_many(list(keys.values()))
    result = {p: cached[k] for p, k in keys.items() if k in cached}
    missing = [p for p in unique if p not in result]

    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            for batch, series_list in zip(batches, pool.map(lambda b: _fetch_batch(b, window), batches)):
                fresh = dict(zip(batch, series_list))
                result.update(fresh)
                cache.set_many({keys[p]: s for p, s in fresh.items()}, settings.WEATHER_CACHE_SECONDS)
    return result
