"""UN Comtrade API v1 connector with auth/preview fallback, rate limits, pagination & redaction."""

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import httpx

logger = logging.getLogger("industria.comtrade")

DATA_API_URL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
PUBLIC_PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
MONTHLY_DATA_API_URL = "https://comtradeapi.un.org/data/v1/get/C/M/HS"
MONTHLY_PUBLIC_PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"

INDIA_COMTRADE_REPORTER_CODE = "699"  # Active UN Comtrade code for India (1975-present)
CHINA_COMTRADE_PARTNER_CODE = "156"
STRATEGIC_PARTNER_CODES = "0,156,410,392,704,276,842,784,36,152,360,458"

# Documented UN Comtrade free-tier operational limits
FREE_TIER_MAX_CALLS_PER_DAY = 500
FREE_TIER_MIN_INTERVAL_SECONDS = 1.0
DATA_API_MAX_RECORDS_PER_CALL = 100_000
PUBLIC_PREVIEW_MAX_RECORDS_PER_CALL = 500


def redact_secrets(text: str, secret: str | None = None) -> str:
    """Strip any API key or subscription header values from logs, errors, or URLs."""
    cleaned = text
    if secret and secret.strip():
        cleaned = cleaned.replace(secret.strip(), "[REDACTED]")
    return cleaned


class ComtradeRateLimitExceeded(RuntimeError):
    """Raised when the daily UN Comtrade free-tier call budget is exhausted."""


class ComtradeRateLimiter:
    """Thread-safe 1 req/sec and 500 req/day rate limiter for UN Comtrade free tier."""

    def __init__(
        self,
        min_interval_seconds: float = FREE_TIER_MIN_INTERVAL_SECONDS,
        max_calls_per_day: int = FREE_TIER_MAX_CALLS_PER_DAY,
        now_fn: Callable[[], float] = time.monotonic,
        today_fn: Callable[[], date] = lambda: datetime.now(UTC).date(),
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._min_interval = min_interval_seconds
        self._max_calls_per_day = max_calls_per_day
        self._now = now_fn
        self._today = today_fn
        self._sleep = sleep_fn
        self._lock = threading.Lock()
        self._last_call_ts: float | None = None
        self._current_day: date = self._today()
        self._calls_today: int = 0

    @property
    def calls_today(self) -> int:
        with self._lock:
            self._rollover_if_needed()
            return self._calls_today

    def _rollover_if_needed(self) -> None:
        today = self._today()
        if today != self._current_day:
            self._current_day = today
            self._calls_today = 0

    def acquire(self) -> None:
        """Reserve a single API slot, enforcing daily quota and per-second spacing."""
        with self._lock:
            self._rollover_if_needed()
            if self._calls_today >= self._max_calls_per_day:
                raise ComtradeRateLimitExceeded(
                    f"UN Comtrade daily limit reached ({self._max_calls_per_day} calls/day)."
                )
            if self._last_call_ts is not None and self._min_interval > 0:
                elapsed = self._now() - self._last_call_ts
                remaining = self._min_interval - elapsed
                if remaining > 0:
                    self._sleep(remaining)
            self._last_call_ts = self._now()
            self._calls_today += 1


DEFAULT_COMTRADE_RATE_LIMITER = ComtradeRateLimiter()


@dataclass(frozen=True)
class ComtradeFetchResult:
    """Structured result from UN Comtrade including audit and completeness metadata."""

    raw_rows: list[dict[str, Any]]
    source_endpoint: str
    source_mode: str
    retrieved_at: datetime
    query_params: dict[str, str]
    content_hash: str
    pages_fetched: int
    possibly_truncated: bool
    warnings: list[str]
    error: str | None = None


def _parse_retry_after(header_val: str | None) -> float | None:
    if not header_val:
        return None
    try:
        seconds = float(header_val.strip())
        return min(10.0, max(0.5, seconds))
    except ValueError:
        return None


def _request_page_with_retry(
    client: httpx.Client,
    url: str,
    params: dict[str, str],
    headers: dict[str, str],
    rate_limiter: ComtradeRateLimiter,
    secret_to_redact: str | None = None,
    max_retries: int = 2,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[dict[str, Any] | None, int | None, str | None]:
    """Execute one rate-limited UN Comtrade GET with exponential backoff and 429 handling."""
    last_error = "unknown error"
    last_status: int | None = None

    for attempt in range(max_retries + 1):
        try:
            rate_limiter.acquire()
        except ComtradeRateLimitExceeded as exc:
            return None, 429, str(exc)

        try:
            resp = client.get(url, params=params, headers=headers)
            last_status = resp.status_code

            if resp.status_code == 429 or resp.status_code >= 500:
                last_error = f"HTTP {resp.status_code}"
                if attempt < max_retries:
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    delay = retry_after if retry_after is not None else (0.5 * (2**attempt))
                    sleep_fn(delay)
                    continue
                return None, last_status, f"UN Comtrade returned {last_error} after retries."

            if resp.status_code in (401, 403):
                return (
                    None,
                    resp.status_code,
                    f"UN Comtrade authentication HTTP {resp.status_code}.",
                )

            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict):
                return (
                    None,
                    resp.status_code,
                    "Unexpected non-object JSON payload from UN Comtrade.",
                )
            if payload.get("error"):
                safe_err = redact_secrets(str(payload["error"]), secret_to_redact)
                return None, resp.status_code, f"UN Comtrade API error: {safe_err}"
            return payload, resp.status_code, None

        except (httpx.TimeoutException, httpx.TransportError, ValueError) as exc:
            safe_exc = redact_secrets(f"{type(exc).__name__}: {exc}", secret_to_redact)
            last_error = safe_exc
            if attempt < max_retries:
                sleep_fn(0.5 * (2**attempt))
                continue
            return None, last_status, f"UN Comtrade request failed ({last_error})."
        except httpx.HTTPStatusError as exc:
            return None, exc.response.status_code, f"UN Comtrade HTTP {exc.response.status_code}."

    return None, last_status, last_error


def _fetch_paginated_batch(
    client: httpx.Client,
    url: str,
    base_params: dict[str, str],
    headers: dict[str, str],
    page_limit: int,
    rate_limiter: ComtradeRateLimiter,
    secret_to_redact: str | None = None,
    max_pages: int = 10,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[list[dict[str, Any]], int, bool, int | None, str | None]:
    """Fetch rows with explicit maxRecords/offset pagination and truncation detection."""
    collected: list[dict[str, Any]] = []
    pages_fetched = 0
    possibly_truncated = False

    for page_idx in range(max_pages):
        offset = page_idx * page_limit
        page_params = {
            **base_params,
            "maxRecords": str(page_limit),
            "offset": str(offset),
        }
        payload, status_code, err = _request_page_with_retry(
            client=client,
            url=url,
            params=page_params,
            headers=headers,
            rate_limiter=rate_limiter,
            secret_to_redact=secret_to_redact,
            sleep_fn=sleep_fn,
        )
        if err or payload is None:
            return collected, pages_fetched, possibly_truncated, status_code, err

        pages_fetched += 1
        rows = payload.get("data", [])
        if not isinstance(rows, list):
            return collected, pages_fetched, possibly_truncated, status_code, "Invalid data list."

        collected.extend(r for r in rows if isinstance(r, dict))

        # Never assume receiving page_limit (e.g. 100,000 or 500) implies completeness
        if len(rows) < page_limit:
            break
        if page_idx == max_pages - 1:
            possibly_truncated = True

    return collected, pages_fetched, possibly_truncated, 200, None


def fetch_un_comtrade_raw(
    hs_codes: list[str],
    period: str = "2024",
    subscription_key: str | None = None,
    timeout_seconds: int = 30,
    partition_size: int = 10,
    data_api_page_limit: int = DATA_API_MAX_RECORDS_PER_CALL,
    preview_page_limit: int = PUBLIC_PREVIEW_MAX_RECORDS_PER_CALL,
    max_pages: int = 5,
    frequency: str = "annual",
    flow_codes: str = "M",
    partner_codes: str = "0,156",
    reporter_code: str = INDIA_COMTRADE_REPORTER_CODE,
    client: httpx.Client | None = None,
    rate_limiter: ComtradeRateLimiter | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> ComtradeFetchResult:
    """Fetch UN Comtrade data preferring authenticated Data API with Public Preview fallback."""
    limiter = rate_limiter or DEFAULT_COMTRADE_RATE_LIMITER
    clean_period = period.replace("CY", "").strip()
    clean_key = subscription_key.strip() if subscription_key and subscription_key.strip() else None
    is_monthly = frequency.strip().casefold() == "monthly"
    auth_url = MONTHLY_DATA_API_URL if is_monthly else DATA_API_URL
    preview_url = MONTHLY_PUBLIC_PREVIEW_URL if is_monthly else PUBLIC_PREVIEW_URL

    warnings: list[str] = []
    if clean_key:
        url = auth_url
        headers = {"Ocp-Apim-Subscription-Key": clean_key}
        mode = "un_comtrade_live"
        page_limit = min(data_api_page_limit, DATA_API_MAX_RECORDS_PER_CALL)
    else:
        url = preview_url
        headers = {}
        mode = "un_comtrade_public_preview"
        page_limit = min(preview_page_limit, PUBLIC_PREVIEW_MAX_RECORDS_PER_CALL)
        warnings.append(
            "UN_COMTRADE_SUBSCRIPTION_KEY not set; queried unauthenticated "
            "UN Comtrade public preview API (500-row limit)."
        )

    hs6_list = sorted({code[:6] for code in hs_codes})
    partitions = [
        hs6_list[i : i + max(1, partition_size)]
        for i in range(0, len(hs6_list), max(1, partition_size))
    ]

    all_rows: list[dict[str, Any]] = []
    total_pages = 0
    any_truncated = False
    last_params: dict[str, str] = {}

    owns_client = client is None
    active_client = client or httpx.Client(timeout=timeout_seconds)

    try:
        for part_codes in partitions:
            period_slices = (
                [p.strip() for p in clean_period.split(",") if p.strip()]
                if mode == "un_comtrade_public_preview" and "," in clean_period
                else [clean_period]
            )
            for period_slice in period_slices:
                base_params = {
                    "reporterCode": reporter_code,
                    "cmdCode": ",".join(part_codes),
                    "partnerCode": partner_codes,
                    "partner2Code": "0",
                    "customsCode": "C00",
                    "motCode": "0",
                    "flowCode": flow_codes,
                    "period": period_slice,
                }
                last_params = base_params
                rows, pages, truncated, status_code, err = _fetch_paginated_batch(
                    client=active_client,
                    url=url,
                    base_params=base_params,
                    headers=headers,
                    page_limit=page_limit,
                    rate_limiter=limiter,
                    secret_to_redact=clean_key,
                    max_pages=max_pages,
                    sleep_fn=sleep_fn,
                )

                # Fallback to Public Preview if authenticated key is rejected (401/403)
                if err and clean_key and status_code in (401, 403):
                    warnings.append(
                        f"Authenticated UN Comtrade key rejected (HTTP {status_code}); "
                        "falling back to Public Preview endpoint."
                    )
                    url = preview_url
                    headers = {}
                    mode = "un_comtrade_public_preview"
                    page_limit = min(preview_page_limit, PUBLIC_PREVIEW_MAX_RECORDS_PER_CALL)
                    preview_periods = (
                        [p.strip() for p in period_slice.split(",") if p.strip()]
                        if "," in period_slice
                        else [period_slice]
                    )
                    rows = []
                    pages = 0
                    truncated = False
                    for prev_p in preview_periods:
                        prev_params = {**base_params, "period": prev_p}
                        p_rows, p_pages, p_trunc, status_code, err = _fetch_paginated_batch(
                            client=active_client,
                            url=url,
                            base_params=prev_params,
                            headers=headers,
                            page_limit=page_limit,
                            rate_limiter=limiter,
                            secret_to_redact=clean_key,
                            max_pages=max_pages,
                            sleep_fn=sleep_fn,
                        )
                        rows.extend(p_rows)
                        pages += p_pages
                        truncated = truncated or p_trunc
                        if err:
                            break

                total_pages += pages
                if truncated:
                    any_truncated = True
                    warnings.append(
                        f"UN Comtrade partition {part_codes} reached {page_limit * max_pages} "
                        "records ceiling; results may be truncated—narrow HS codes or periods."
                    )

                if err:
                    safe_err = redact_secrets(err, clean_key)
                    return ComtradeFetchResult(
                        raw_rows=[],
                        source_endpoint=url,
                        source_mode="curated_snapshot",
                        retrieved_at=datetime.now(UTC),
                        query_params=last_params,
                        content_hash="",
                        pages_fetched=total_pages,
                        possibly_truncated=any_truncated,
                        warnings=warnings,
                        error=safe_err,
                    )

                all_rows.extend(rows)
    finally:
        if owns_client:
            active_client.close()

    retrieved_at = datetime.now(UTC)
    content_hash = hashlib.sha256(
        json.dumps(all_rows, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    logger.info(
        "UN Comtrade fetch completed endpoint=%s mode=%s period=%s rows=%d pages=%d hash=%s",
        url,
        mode,
        clean_period,
        len(all_rows),
        total_pages,
        f"sha256:{content_hash[:16]}",
    )

    return ComtradeFetchResult(
        raw_rows=all_rows,
        source_endpoint=url,
        source_mode=mode,
        retrieved_at=retrieved_at,
        query_params=last_params,
        content_hash=f"sha256:{content_hash}",
        pages_fetched=total_pages,
        possibly_truncated=any_truncated,
        warnings=warnings,
        error=None,
    )
