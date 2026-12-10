"""Regression tests for REM-C1-02 — Agent 1 / Agent 3 / Command Centre metric parity."""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.agents.manufacturing_opportunity import _extract_hs_exposures
from app.schemas.domain import TradeObservationSchema
from app.services.trade_analytics import (
    compute_canonical_hs_import_summary,
    compute_corridor_analytics,
)


def _obs(
    obs_id: str,
    hs_code: str,
    period: str,
    flow: str,
    country: str,
    usd: float,
    is_china: bool,
    is_illustrative: bool = False,
) -> TradeObservationSchema:
    now = datetime(2026, 12, 10, tzinfo=UTC)
    return TradeObservationSchema(
        observation_id=obs_id,
        hs_code=hs_code,
        hs_revision="HS2022",
        commodity_name=f"Commodity {hs_code}",
        period=period,
        frequency="annual",
        flow_direction=flow,  # type: ignore[arg-type]
        origin_country=country,
        is_china=is_china,
        import_value_usd=usd,
        source_id="src-test",
        publication_date=date(2025, 3, 1),
        retrieved_at=now,
        is_illustrative=is_illustrative,
    )


def test_canonical_hs_metrics_exclude_exports_world_and_illustrative_fy_h1() -> None:
    observations = [
        # 85076000: live CY2024 imports ($2,795.94M, 91.3% China) + exports & demo
        _obs("o1", "85076000", "CY2024", "import", "China", 2_553_179_920.84, True),
        _obs("o2", "85076000", "CY2024", "import", "Rest of World", 242_756_277.0, False),
        _obs("o3", "85076000", "CY2024", "import", "World", 2_795_936_197.84, False),
        _obs("o4", "85076000", "CY2024", "export", "United States", 91_665_966.99, False),
        _obs("o5", "85076000", "FY26-H1", "import", "China", 1_820_000_000.0, True, True),
        # 28369100: live CY2024 imports ($10.98M total, $2.48M China = 22.6%), plus exports
        _obs("o6", "28369100", "CY2024", "import", "China", 2_477_772.5, True),
        _obs("o7", "28369100", "CY2024", "import", "Chile", 8_499_247.87, False),
        _obs("o8", "28369100", "CY2024", "export", "Germany", 3_707_675.85, False),
        # 28252000: live CY2024 imports ($22.40M total, $8.83M China = 39.4%), plus exports
        _obs("o9", "28252000", "CY2024", "import", "China", 8_831_713.66, True),
        _obs("o10", "28252000", "CY2024", "import", "Rest of World", 13_573_201.88, False),
        _obs("o11", "28252000", "CY2024", "export", "Japan", 2_126_691.86, False),
    ]

    corridor = compute_corridor_analytics(observations, include_illustrative=False)
    by_hs = {item.hs_code: item for item in corridor.items}
    exposures = {
        item.hs_code: item
        for item in _extract_hs_exposures(observations, ["85076000", "28369100", "28252000"])
    }

    for hs, exp_total_m, exp_china_pct in [
        ("85076000", 2795.94, 91.3),
        ("28369100", 10.98, 22.6),
        ("28252000", 22.40, 39.4),
    ]:
        canon = compute_canonical_hs_import_summary(observations, hs, prefer_live=True)
        assert canon is not None
        assert canon.latest_period == "CY2024"
        assert round(canon.total_import_usd / 1_000_000.0, 2) == exp_total_m
        assert canon.china_share_pct == exp_china_pct

        assert round(by_hs[hs].total_import_usd / 1_000_000.0, 2) == exp_total_m
        assert by_hs[hs].china_share_pct == exp_china_pct

        assert exposures[hs].period == "CY2024"
        assert exposures[hs].total_import_usd_million == exp_total_m
        assert exposures[hs].china_share_pct == exp_china_pct
