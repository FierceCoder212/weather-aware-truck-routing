"""Place search: Photon (OpenStreetMap, addresses + places) with Open-Meteo as fallback.

Both are free and keyless. Photon is tried first with a short timeout because it
also matches addresses; if it is slow, down or finds nothing, Open-Meteo's
geocoder (city-level, very reliable) answers instead, so autocomplete never hangs.
"""

import hashlib
import logging

from django.conf import settings
from django.core.cache import cache

from .http import ExternalServiceError, get_json

logger = logging.getLogger(__name__)

CACHE_SECONDS = 24 * 3600
PHOTON_TIMEOUT_S = 4
FALLBACK_TIMEOUT_S = 8
PHOTON_DOWN_KEY = "geo:photon-down"
PHOTON_COOLDOWN_S = 300  # after a failure, skip Photon for a while so typing stays fast


class GeocodingError(ExternalServiceError):
    pass


def _join(*parts: str | None) -> str:
    seen: list[str] = []
    for part in parts:
        if part and part not in seen:
            seen.append(part)
    return ", ".join(seen)


def _photon(query: str, limit: int) -> list[dict]:
    data = get_json(
        settings.PHOTON_BASE_URL,
        {"q": query, "limit": limit, "lang": "en"},
        error_cls=GeocodingError,
        service="Photon geocoder",
        timeout=PHOTON_TIMEOUT_S,
        attempts=1,
    )
    results = []
    for feature in data.get("features", []):
        lon, lat = feature["geometry"]["coordinates"]
        p = feature.get("properties", {})
        label = _join(p.get("name"), p.get("city"), p.get("county"), p.get("state"), p.get("country"))
        results.append({"label": label, "lat": lat, "lon": lon})
    return results


def _open_meteo(query: str, limit: int) -> list[dict]:
    data = get_json(
        settings.OPEN_METEO_GEOCODING_URL,
        {"name": query, "count": limit, "language": "en", "format": "json"},
        error_cls=GeocodingError,
        service="Open-Meteo geocoder",
        timeout=FALLBACK_TIMEOUT_S,
    )
    return [
        {"label": _join(r.get("name"), r.get("admin1"), r.get("country")), "lat": r["latitude"], "lon": r["longitude"]}
        for r in data.get("results", [])
    ]


def search(query: str, limit: int = 6) -> list[dict]:
    query = query.strip()
    key = f"geo:{limit}:{hashlib.sha1(query.lower().encode()).hexdigest()}"
    if (hit := cache.get(key)) is not None:
        return hit

    results = []
    if not cache.get(PHOTON_DOWN_KEY):
        try:
            results = _photon(query, limit)
        except GeocodingError as exc:
            logger.warning("Photon failed, using Open-Meteo for %ds: %s", PHOTON_COOLDOWN_S, exc)
            cache.set(PHOTON_DOWN_KEY, True, PHOTON_COOLDOWN_S)
    if not results:
        results = _open_meteo(query, limit)
    cache.set(key, results, CACHE_SECONDS)
    return results
