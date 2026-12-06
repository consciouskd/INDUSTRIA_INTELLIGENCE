"""Tests for UN Comtrade connector: auth, fallback, rate limits, pagination, and redaction."""

import logging
from datetime import date

import httpx
import pytest

from app.agents.import_intelligence import (
    fetch_un_comtrade_observations,
    run_import_intelligence_agent,
)
from app.connectors.un_comtrade import (
    DATA_API_MAX_RECORDS_PER_CALL,
    DATA_API_URL,
    INDIA_COMTRADE_REPORTER_CODE,
    PUBLIC_PREVIEW_MAX_RECORDS_PER_CALL,
    PUBLIC_PREVIEW_URL,
    ComtradeRateLimiter,
    ComtradeRateLimitExceeded,
    fetch_un_comtrade_raw,
    redact_secrets,
)
from app.providers.base import MockModelProvider
from app.schemas.domain import ImportIntelligenceRunRequest


def _sample_row(cmd_code: str, partner_code: int, value: float) -> dict[str, object]:
    return {
        "reporterCode": 699,
        "period": 2024,
        "cmdCode": cmd_code,
        "cmdDesc": f"HS {cmd_code}",
        "partnerCode": partner_code,
        "partnerDesc": "World" if partner_code == 0 else "China",
        "partner2Code": 0,
        "customsCode": "C00",
        "motCode": 0,
        "flowCode": "M",
        "cifvalue": value,
        "primaryValue": value,
        "netWgt": 1000.0,
        "qtyUnitCode": 8,
        "qtyUnitAbbr": "kg",
    }


def test_authenticated_data_api_uses_subscription_header_and_100k_limit() -> None:
    captured_requests: list[httpx.Request] = []
    secret_key = "test-comtrade-sub-secret-987"

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(
            200,
            json={
                "count": 2,
                "data": [
                    _sample_row("850760", 0, 100_000_000.0),
                    _sample_row("850760", 156, 80_000_000.0),
                ],
            },
        )

    limiter = ComtradeRateLimiter(min_interval_seconds=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_un_comtrade_raw(
            hs_codes=["85076000"],
            period="2024",
            subscription_key=secret_key,
            client=client,
            rate_limiter=limiter,
            sleep_fn=lambda _: None,
        )

    assert result.error is None
    assert result.source_mode == "un_comtrade_live"
    assert result.source_endpoint == DATA_API_URL
    assert len(result.raw_rows) == 2
    assert result.content_hash.startswith("sha256:")
    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert str(req.url).startswith(DATA_API_URL)
    assert req.headers.get("Ocp-Apim-Subscription-Key") == secret_key
    assert req.url.params["reporterCode"] == INDIA_COMTRADE_REPORTER_CODE
    assert req.url.params["maxRecords"] == str(DATA_API_MAX_RECORDS_PER_CALL)
    assert secret_key not in str(req.url)
    assert secret_key not in " ".join(result.warnings)


def test_missing_key_uses_public_preview_500_limit() -> None:
    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(
            200,
            json={"count": 1, "data": [_sample_row("850760", 0, 10_000_000.0)]},
        )

    limiter = ComtradeRateLimiter(min_interval_seconds=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_un_comtrade_raw(
            hs_codes=["85076000"],
            period="2024",
            subscription_key=None,
            client=client,
            rate_limiter=limiter,
            sleep_fn=lambda _: None,
        )

    assert result.error is None
    assert result.source_mode == "un_comtrade_public_preview"
    assert result.source_endpoint == PUBLIC_PREVIEW_URL
    assert captured_requests[0].headers.get("Ocp-Apim-Subscription-Key") is None
    assert captured_requests[0].url.params["maxRecords"] == str(PUBLIC_PREVIEW_MAX_RECORDS_PER_CALL)
    assert any("UN_COMTRADE_SUBSCRIPTION_KEY not set" in w for w in result.warnings)


def test_rejected_subscription_key_falls_back_to_public_preview() -> None:
    endpoints_called: list[str] = []
    secret_key = "rejected-secret-key-xyz"

    def handler(request: httpx.Request) -> httpx.Response:
        endpoints_called.append(f"{request.url.scheme}://{request.url.host}{request.url.path}")
        if str(request.url).startswith(DATA_API_URL):
            return httpx.Response(401, json={"message": f"Invalid key {secret_key}"})
        return httpx.Response(
            200,
            json={
                "count": 2,
                "data": [
                    _sample_row("854143", 0, 50_000_000.0),
                    _sample_row("854143", 156, 40_000_000.0),
                ],
            },
        )

    limiter = ComtradeRateLimiter(min_interval_seconds=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_un_comtrade_raw(
            hs_codes=["85414300"],
            period="2024",
            subscription_key=secret_key,
            client=client,
            rate_limiter=limiter,
            sleep_fn=lambda _: None,
        )

    assert result.error is None
    assert result.source_mode == "un_comtrade_public_preview"
    assert endpoints_called == [DATA_API_URL, PUBLIC_PREVIEW_URL]
    assert any("falling back to Public Preview" in w for w in result.warnings)
    assert secret_key not in " ".join(result.warnings)


def test_rate_limiter_enforces_1_call_per_second_and_500_per_day() -> None:
    clock = {"now": 100.0}
    sleeps: list[float] = []
    day = {"val": date(2026, 12, 7)}

    def now_fn() -> float:
        return clock["now"]

    def sleep_fn(seconds: float) -> None:
        sleeps.append(seconds)
        clock["now"] += seconds

    limiter = ComtradeRateLimiter(
        min_interval_seconds=1.0,
        max_calls_per_day=3,
        now_fn=now_fn,
        today_fn=lambda: day["val"],
        sleep_fn=sleep_fn,
    )

    limiter.acquire()
    clock["now"] += 0.25  # 0.75s remaining before next call allowed
    limiter.acquire()
    assert sleeps == [pytest.approx(0.75)]
    clock["now"] += 1.5
    limiter.acquire()
    assert limiter.calls_today == 3

    with pytest.raises(ComtradeRateLimitExceeded):
        limiter.acquire()

    # UTC day rollover resets counter cleanly
    day["val"] = date(2026, 12, 8)
    assert limiter.calls_today == 0
    limiter.acquire()
    assert limiter.calls_today == 1


def test_429_retry_after_and_timeout_backoff() -> None:
    attempts = {"count": 0}
    sleep_delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"error": "rate limit"})
        if attempts["count"] == 2:
            raise httpx.ReadTimeout("simulated timeout", request=request)
        return httpx.Response(200, json={"count": 1, "data": [_sample_row("850760", 0, 1000.0)]})

    limiter = ComtradeRateLimiter(min_interval_seconds=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_un_comtrade_raw(
            hs_codes=["85076000"],
            subscription_key="live-key-123",
            client=client,
            rate_limiter=limiter,
            sleep_fn=sleep_delays.append,
        )

    assert result.error is None
    assert attempts["count"] == 3
    assert sleep_delays == [2.0, 1.0]  # Retry-After=2.0s then exponential backoff 0.5 * 2^1 = 1.0s


def test_pagination_partitioning_and_truncation_warning() -> None:
    seen_offsets: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        cmd = request.url.params["cmdCode"]
        offset = request.url.params["offset"]
        seen_offsets.append((cmd, offset))
        # Partition 1 has 2 full pages -> hits max_pages=2 ceiling -> possibly_truncated=True
        if cmd == "282739,850760":
            return httpx.Response(
                200,
                json={
                    "data": [
                        _sample_row("850760", 0, 100.0 + int(offset)),
                        _sample_row("282739", 156, 50.0 + int(offset)),
                    ]
                },
            )
        # Partition 2 finishes cleanly on page 1 (< page_limit)
        return httpx.Response(200, json={"data": [_sample_row("854143", 0, 250.0)]})

    limiter = ComtradeRateLimiter(min_interval_seconds=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = fetch_un_comtrade_raw(
            hs_codes=["85076000", "28273900", "85414300"],
            subscription_key="live-key-pagination",
            partition_size=2,
            data_api_page_limit=2,
            max_pages=2,
            client=client,
            rate_limiter=limiter,
            sleep_fn=lambda _: None,
        )

    assert result.error is None
    assert result.pages_fetched == 3
    assert result.possibly_truncated is True
    assert len(result.raw_rows) == 5
    assert seen_offsets == [
        ("282739,850760", "0"),
        ("282739,850760", "2"),
        ("854143", "0"),
    ]
    assert any("results may be truncated" in w for w in result.warnings)


def test_secret_redaction_prevents_key_leaks_in_errors_warnings_and_logs(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = "super-secret-comtrade-api-key-99999"
    assert redact_secrets(f"failed with key={secret}", secret) == "failed with key=[REDACTED]"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=f"Upstream rejected key {secret}")

    def failing_raw(*args: object, **kwargs: object):
        limiter = ComtradeRateLimiter(min_interval_seconds=0.0)
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            return fetch_un_comtrade_raw(
                hs_codes=["85076000"],
                subscription_key=secret,
                client=c,
                rate_limiter=limiter,
                sleep_fn=lambda _: None,
            )

    monkeypatch.setenv("UN_COMTRADE_SUBSCRIPTION_KEY", secret)
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        import app.agents.import_intelligence as imp_mod

        monkeypatch.setattr(imp_mod, "fetch_un_comtrade_raw", failing_raw)
        with caplog.at_level(logging.INFO):
            run_record = run_import_intelligence_agent(
                provider=MockModelProvider(),
                request=ImportIntelligenceRunRequest(use_live_comtrade=True),
            )
    finally:
        get_settings.cache_clear()

    assert run_record.source_mode == "curated_snapshot"
    combined_warnings = " ".join(run_record.warnings)
    assert secret not in combined_warnings
    assert secret not in caplog.text


def test_missing_partner2_and_zero_qty_integrity_via_observations() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        rows = [
            _sample_row("850760", 0, 120_000_000.0),
            {
                **_sample_row("850760", 156, 90_000_000.0),
                "netWgt": 0.0,
                "qtyUnitCode": -1,
                "qtyUnitAbbr": "",
            },
            # Non-zero partner2Code re-export row must be excluded
            {**_sample_row("850760", 156, 5_000_000.0), "partner2Code": 842},
        ]
        return httpx.Response(200, json={"data": rows})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        obs, sources, mode, err, warnings = fetch_un_comtrade_observations(
            hs_codes=["85076000"],
            subscription_key="live-key-integrity",
            client=client,
        )

    assert err is None
    assert mode == "un_comtrade_live"
    assert warnings == []
    assert len(obs) == 2
    chn = next(o for o in obs if o.is_china)
    assert chn.quantity is None
    assert chn.quantity_unit == "unknown"
    assert chn.china_share_pct == 75.0
    assert sources[0].content_hash and sources[0].content_hash.startswith("sha256:")
