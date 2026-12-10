"""Place search via Photon (OpenStreetMap data, no API key)."""

import hashlib

from django.conf import settings
from django.core.cache import cache

from .http import ExternalServiceError, get_json

CACHE_SECONDS = 24 * 3600


class GeocodingError(ExternalServiceError):
    pass


def _label(props: dict) -> str:
    parts = [props.get("name")]
    for key in ("city", "county", "state", "country"):
        value = props.get(key)
        if value and value not in parts:
            parts.append(value)
    return ", ".join(p for p in parts if p)


def search(query: str, limit: int = 6) -> list[dict]:
    query = query.strip()
    key = f"geo:{limit}:{hashlib.sha1(query.lower().encode()).hexdigest()}"
    if (hit := cache.get(key)) is not None:
        return hit

    data = get_json(
        settings.PHOTON_BASE_URL,
        {"q": query, "limit": limit, "lang": "en"},
        error_cls=GeocodingError,
        service="Photon geocoder",
    )
    results = []
    for feature in data.get("features", []):
        lon, lat = feature["geometry"]["coordinates"]
        results.append({"label": _label(feature.get("properties", {})), "lat": lat, "lon": lon})
    cache.set(key, results, CACHE_SECONDS)
    return results
