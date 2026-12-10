"""Weather heatmap along the trip corridor.

The grid is square in Web Mercator space so that, on the client, a canvas with one
pixel per cell maps 1:1 onto the Leaflet map and can be smoothly upscaled. Only
cells within the corridor (a buffer around every route) are forecast; the cell
size grows until the corridor fits the request budget, which keeps the number of
weather lookups bounded for any trip length.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geo import LatLon, haversine_m, lat_to_merc_y, merc_y_to_lat
from .risk import assess
from .weather import Series, snap

FORECAST_HOURS = 48
MAX_CELLS = 180
MIN_CELL_KM = 8.0
KM_PER_DEG = 111.32


@dataclass
class Grid:
    west: float
    north_y: float  # mercator y (radians) of the top edge
    dx_deg: float  # cell width in degrees of longitude
    cols: int
    rows: int
    corridor_km: float
    cells: list[tuple[int, LatLon]]  # (row * cols + col, cell centre), row 0 = north

    @property
    def dy(self) -> float:
        return math.radians(self.dx_deg)

    @property
    def bounds(self) -> list[list[float]]:
        south = merc_y_to_lat(self.north_y - self.rows * self.dy)
        north = merc_y_to_lat(self.north_y)
        east = self.west + self.cols * self.dx_deg
        return [[south, self.west], [north, east]]


def _densify(line: list[LatLon], spacing_km: float) -> list[LatLon]:
    out = [line[0]]
    for a, b in zip(line, line[1:]):
        n = max(1, math.ceil(haversine_m(a, b) / 1000 / spacing_km))
        out.extend((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1))
    return out


def _corridor_cells(
    lines: list[list[LatLon]], west: float, north_y: float, dx_deg: float, cols: int, rows: int, corridor_km: float
) -> set[tuple[int, int]]:
    dy = math.radians(dx_deg)
    cells: set[tuple[int, int]] = set()
    cell_km_equator = dx_deg * KM_PER_DEG
    for line in lines:
        for lat, lon in _densify(line, cell_km_equator * math.cos(math.radians(line[0][0])) / 2):
            col_f = (lon - west) / dx_deg
            row_f = (north_y - lat_to_merc_y(lat)) / dy
            radius = corridor_km / (cell_km_equator * math.cos(math.radians(lat)))
            reach = math.ceil(radius)
            c0, r0 = int(col_f), int(row_f)
            for r in range(max(0, r0 - reach), min(rows, r0 + reach + 1)):
                for c in range(max(0, c0 - reach), min(cols, c0 + reach + 1)):
                    if (c + 0.5 - col_f) ** 2 + (r + 0.5 - row_f) ** 2 <= radius * radius:
                        cells.add((r, c))
    return cells


def build_grid(lines: list[list[LatLon]]) -> Grid:
    lats = [p[0] for line in lines for p in line]
    lons = [p[1] for line in lines for p in line]
    mid_lat = (min(lats) + max(lats)) / 2
    cos_mid = math.cos(math.radians(mid_lat))
    diag_km = haversine_m((min(lats), min(lons)), (max(lats), max(lons))) / 1000
    corridor_km = min(80.0, max(30.0, diag_km * 0.05))

    pad_lat = corridor_km / KM_PER_DEG
    pad_lon = corridor_km / (KM_PER_DEG * cos_mid)
    west, east = min(lons) - pad_lon, max(lons) + pad_lon
    north_y, south_y = lat_to_merc_y(max(lats) + pad_lat), lat_to_merc_y(min(lats) - pad_lat)

    cell_km = max(MIN_CELL_KM, diag_km / 50)
    while True:
        dx_deg = cell_km / (KM_PER_DEG * cos_mid)
        cols = math.ceil((east - west) / dx_deg)
        rows = math.ceil((north_y - south_y) / math.radians(dx_deg))
        cells = _corridor_cells(lines, west, north_y, dx_deg, cols, rows, corridor_km)
        if len(cells) <= MAX_CELLS:
            break
        cell_km *= 1.2

    dy = math.radians(dx_deg)
    centres = [
        (r * cols + c, (merc_y_to_lat(north_y - (r + 0.5) * dy), west + (c + 0.5) * dx_deg))
        for r, c in sorted(cells)
    ]
    return Grid(west, north_y, dx_deg, cols, rows, corridor_km, centres)


def heatmap_payload(grid: Grid, forecasts: dict[LatLon, Series], departure: datetime, load_lb: float) -> dict:
    """Per-hour values for every corridor cell (None where no forecast exists)."""
    frames = [departure + timedelta(hours=h) for h in range(FORECAST_HOURS + 1)]
    series = [forecasts.get(snap(point)) for _, point in grid.cells]
    values: dict[str, list[list]] = {"risk": [], "wind": [], "rain": [], "snow": []}
    for when in frames:
        samples = [s.sample(when.timestamp()) if s else None for s in series]
        values["risk"].append(
            [int(assess(x.wind_mph, x.rain_in, x.snow_in, load_lb).level) if x else None for x in samples]
        )
        values["wind"].append([round(x.wind_mph, 1) if x else None for x in samples])
        values["rain"].append([round(x.rain_in, 3) if x else None for x in samples])
        values["snow"].append([round(x.snow_in, 3) if x else None for x in samples])

    return {
        "bounds": grid.bounds,
        "cols": grid.cols,
        "rows": grid.rows,
        "corridor_km": round(grid.corridor_km, 1),
        "cells": [index for index, _ in grid.cells],
        "times": [f.isoformat() for f in frames],
        "values": values,
    }
