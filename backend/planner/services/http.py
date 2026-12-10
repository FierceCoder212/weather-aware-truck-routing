"""Shared HTTP helper for third-party APIs: one session, timeouts, polite retries."""

import logging
import time

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Kept well under the 60 s serverless limit even when a request is retried.
TIMEOUT_S = 20
RETRY_STATUSES = {429, 502, 503, 504}
MAX_ATTEMPTS = 2

_session = requests.Session()


class ExternalServiceError(Exception):
    """A third-party service failed; the message is safe to show to the user."""


def get_json(
    url: str,
    params: dict,
    *,
    error_cls: type[ExternalServiceError],
    service: str,
    timeout: float = TIMEOUT_S,
    attempts: int = MAX_ATTEMPTS,
) -> dict | list:
    headers = {"User-Agent": settings.HTTP_USER_AGENT}
    for attempt in range(1, attempts + 1):
        try:
            response = _session.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            logger.warning("%s request failed (attempt %d): %s", service, attempt, exc)
            if attempt == attempts:
                raise error_cls(f"{service} is unreachable right now. Please try again.") from exc
        else:
            if response.status_code not in RETRY_STATUSES:
                break
            logger.warning("%s returned %d (attempt %d)", service, response.status_code, attempt)
            if attempt == attempts:
                if response.status_code == 429:
                    raise error_cls(f"{service} rate limit reached. Please wait a minute and retry.")
                raise error_cls(f"{service} is temporarily unavailable ({response.status_code}).")
        time.sleep(0.8 * attempt)

    try:
        data = response.json()
    except ValueError as exc:
        raise error_cls(f"{service} returned an invalid response.") from exc
    if response.status_code >= 400:
        reason = data.get("reason") or data.get("message") if isinstance(data, dict) else None
        # OSRM reports "NoRoute" etc. with a 400 and a JSON body; let the caller interpret it.
        if not (isinstance(data, dict) and "code" in data):
            raise error_cls(f"{service} error ({response.status_code}): {reason or 'request rejected'}")
    return data
