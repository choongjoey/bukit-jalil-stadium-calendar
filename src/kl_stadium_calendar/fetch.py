from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import requests
from requests.utils import get_encoding_from_headers

from .models import FetchResult

# Temporary by definition. A 401/403/405 is a refusal: never retried or worked around.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_WAIT = 30.0


@dataclass(frozen=True)
class Fetcher:
    timeout_seconds: int = 20
    user_agent: str = "kl-stadium-calendar/0.1 (+https://github.com/)"
    retry_waits: tuple[float, ...] = (3.0, 10.0)

    def get(self, url: str) -> FetchResult:
        response = self._request(
            "GET",
            url,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "application/rss+xml;q=0.9,application/atom+xml;q=0.9,"
                "text/calendar;q=0.9,application/json;q=0.8,*/*;q=0.7",
                "User-Agent": self.user_agent,
            },
        )
        if get_encoding_from_headers(response.headers) is None:
            response.encoding = response.apparent_encoding
        return FetchResult(
            url=url,
            final_url=response.url,
            status_code=response.status_code,
            content_type=response.headers.get("content-type", ""),
            text=response.text,
            headers={key.lower(): value for key, value in response.headers.items()},
        )

    def post_json(self, url: str, payload: dict[str, Any]) -> FetchResult:
        response = self._request(
            "POST",
            url,
            headers={
                "Accept": "application/json,text/plain;q=0.9,*/*;q=0.7",
                "Content-Type": "application/json",
                "User-Agent": self.user_agent,
            },
            json=payload,
        )
        if get_encoding_from_headers(response.headers) is None:
            response.encoding = response.apparent_encoding
        return FetchResult(
            url=url,
            final_url=response.url,
            status_code=response.status_code,
            content_type=response.headers.get("content-type", ""),
            text=response.text,
            headers={key.lower(): value for key, value in response.headers.items()},
        )

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """Send a request, retrying temporary failures. Raises on any final error status."""
        for wait in (*self.retry_waits, None):
            try:
                response = requests.request(method, url, timeout=self.timeout_seconds, **kwargs)
            except (requests.ConnectionError, requests.Timeout):
                if wait is None:
                    raise
            else:
                if wait is None or response.status_code not in RETRY_STATUSES:
                    response.raise_for_status()
                    return response
                wait = _retry_after(response, wait)
                if wait > MAX_RETRY_WAIT:
                    response.raise_for_status()
            time.sleep(wait)
        raise AssertionError("unreachable")


def _retry_after(response: requests.Response, default: float) -> float:
    """Seconds the server asked us to wait, if it gave a number."""
    value = response.headers.get("retry-after", "").strip()
    return max(default, float(value)) if value.isdecimal() else default
