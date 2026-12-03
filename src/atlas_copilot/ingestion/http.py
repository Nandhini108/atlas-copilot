"""Resilient pagination for the Atlas ticket API."""

import random
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx


class IngestError(RuntimeError):
    """An API response or quality gate prevents a trustworthy ingest."""


RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class FetchResult:
    items: list[object]
    failed_page: int | None
    retries: int


def _retry_after(response: httpx.Response | None, cap: float) -> float | None:
    if response is None:
        return None
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return min(max(float(value), 0.0), cap)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        return min(max((retry_at - datetime.now(UTC)).total_seconds(), 0.0), cap)


def backoff(
    attempt: int,
    response: httpx.Response | None = None,
    *,
    base: float = 1.0,
    cap: float = 30.0,
) -> float:
    """Return Retry-After when valid, otherwise capped exponential jitter."""
    server_delay = _retry_after(response, cap)
    if server_delay is not None:
        return server_delay
    return random.uniform(0.0, min(cap, base * (2**attempt)))


def fetch_pages(
    client: httpx.Client,
    path: str,
    *,
    page_size: int = 20,
    tries: int = 5,
) -> FetchResult:
    """Fetch all advertised pages, preserving records if one page remains down."""
    if page_size <= 0:
        raise ValueError("page_size must be positive")
    if tries <= 0:
        raise ValueError("tries must be positive")

    items: list[object] = []
    page: int | None = 1
    retries = 0
    seen_pages: set[int] = set()

    while page is not None:
        if page in seen_pages:
            raise IngestError(f"{path}: API repeated page {page}")
        seen_pages.add(page)
        response: httpx.Response | None = None
        for attempt in range(tries):
            try:
                response = client.get(
                    path,
                    params={"page": page, "size": page_size},
                )
            except httpx.TransportError:
                response = None

            if response is not None and response.status_code not in RETRYABLE_STATUSES:
                response.raise_for_status()
                break

            if attempt < tries - 1:
                retries += 1
                time.sleep(backoff(attempt, response))

        if response is None or response.status_code in RETRYABLE_STATUSES:
            return FetchResult(items=items, failed_page=page, retries=retries)

        try:
            body: Any = response.json()
        except ValueError as error:
            raise IngestError(f"{path}: page {page} returned invalid JSON") from error
        if not isinstance(body, Mapping):
            raise IngestError(f"{path}: page {page} response must be an object")

        page_items = body.get("items")
        next_page = body.get("next_page")
        if not isinstance(page_items, list):
            raise IngestError(f"{path}: page {page} is missing an items list")
        if next_page is not None and (type(next_page) is not int or next_page <= 0):
            raise IngestError(f"{path}: page {page} has invalid next_page")

        items.extend(page_items)
        page = next_page

    return FetchResult(items=items, failed_page=None, retries=retries)
