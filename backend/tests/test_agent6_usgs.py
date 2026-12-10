"""Tests for Agent 6 Milestone 6.1 & 6.1.1: USGS MCS Vertical Slice & Analytical Corrections."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.critical_minerals import _series_tag
from app.connectors.usgs_mcs import parse_usgs_mcs_csv, parse_usgs_numeric_token
from app.db.session import get_db
from app.main import app
from app.models.entities import AuditEventORM, Base, EvidenceFindingORM

_SAMPLE_USGS_CSV = (
    "\ufeffSOURCE,COMMODITY,COUNTRY,TYPE,UNIT_MEAS,PROD_2023,PROD_EST_ 2024,PROD_NOTES,"
    "CAP_2023,CAP_EST_ 2024,CAP_NOTES,RESERVES_2024,RESERVE_NOTES\n"
    'MCS2025,Lithium ,United States,Mine production,"metric tons",W,W,W for 23-24,,,,1800000,\n'
    'MCS2025,Lithium ,Australia,Mine production,"thousand metric tons",91.7,88.0,,,,,7000,\n'
    'MCS2025,Lithium ,Brazil,Mine production,"metric tons",5260e,10000,,,,,390000,\n'
    'MCS2025,Lithium ,World total (rounded),Mine production,"metric tons",'
    '180000,240000,,,,,30000000,\n'
    'MCS2025,Copper,Chile,Mine production,"metric tons",5250000,5300000,,,,,190000000,\n'
    'MCS2025,Copper,World total (rounded),Mine production,"metric tons",'
    '22600000,23000000,,,,,980000000,\n'
    'MCS2025,Copper,China,Refinery production,"metric tons",12000000,12500000,'
    ',13000000,13500000,,,\n'
    'MCS2025,Copper,World total (rounded),Refinery production,"metric tons",'
    '26500000,27000000,,30000000,31000000,,,\n'
    'MCS2025,Cobalt,India,Mine production,"metric tons",—,—,,,,,NA,NA\n'
    'MCS2025,Tungsten,Unknown,Mine production,"metric tons",XX,NA,,,,,XX,\n'
)


def test_usgs_special_tokens_e_suffix_and_unit_normalization() -> None:
    """Verify W/XX/NA/em-dash stay NULL and e-suffix works with or without notes."""
    w_tok = parse_usgs_numeric_token("W")
    xx_tok = parse_usgs_numeric_token("XX")
    na_tok = parse_usgs_numeric_token("NA")
    dash_tok = parse_usgs_numeric_token("—")

    # Attached e suffix with NO supporting notes -> numeric value + is_estimated=True
    e_no_note = parse_usgs_numeric_token("5260e")
    e_with_note = parse_usgs_numeric_token("5,260e", "estimated 2023")
    plain_num = parse_usgs_numeric_token("5260")

    assert w_tok.value is None and w_tok.token_flag == "withheld_W"
    assert xx_tok.value is None and xx_tok.token_flag == "not_applicable_XX"
    assert na_tok.value is None and na_tok.token_flag == "not_available_NA"
    assert dash_tok.value is None and dash_tok.token_flag == "zero_dash"

    assert e_no_note.value == 5260.0 and e_no_note.is_estimated is True
    assert e_no_note.token_flag == "estimated" and e_no_note.raw_repr == "5260e"
    assert e_with_note.value == 5260.0 and e_with_note.is_estimated is True
    assert plain_num.value == 5260.0 and plain_num.is_estimated is False
    assert plain_num.token_flag == "numeric"

    rows, total = parse_usgs_mcs_csv(_SAMPLE_USGS_CSV, strategic_only=True)
    assert total == 10
    assert len(rows) == 10
    aus = next(r for r in rows if r.country == "Australia")
    assert aus.prod_2023_tonnes == 91_700.0
    assert aus.prod_2024_est_tonnes == 88_000.0
    assert aus.reserves_2024_tonnes == 7_000_000.0


def test_usgs_ingestion_separates_est_capacity_and_type_series(tmp_path: Path) -> None:
    """Verify 2024 est prod, capacity, TYPE grouping, and idempotent reruns."""
    db_file = tmp_path / "usgs611.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_db() -> Generator[object, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as client:
            res1 = client.post(
                "/api/v1/ingestion/minerals/usgs-sync",
                json={"strategic_only": True, "csv_text": _SAMPLE_USGS_CSV},
            )
            assert res1.status_code == 201
            assert res1.json()["error"] is None

            # Rerun must be strictly idempotent (zero duplicate rows)
            res2 = client.post(
                "/api/v1/ingestion/minerals/usgs-sync",
                json={"strategic_only": True, "csv_text": _SAMPLE_USGS_CSV},
            )
            assert res2.status_code == 201

            mine_tag = _series_tag("Mine production")
            ref_tag = _series_tag("Refinery production")

            with session_local() as check_db:
                # Brazil has 5260e with NO note -> claim_type="estimate" on CY2023,
                # plus separate CY2024 estimated production finding
                br23 = check_db.get(
                    EvidenceFindingORM, f"find-min-usgs-lithium-brazil-{mine_tag}-prod2023"
                )
                br24 = check_db.get(
                    EvidenceFindingORM, f"find-min-usgs-lithium-brazil-{mine_tag}-prod2024est"
                )
                assert br23 is not None
                assert br23.claim_type == "estimate" and br23.period == "CY2023"
                assert br24 is not None
                assert br24.claim_type == "estimate" and br24.period == "CY2024"
                assert br23.value_text == "5260.0" and br24.value_text == "10000.0"

                # Capacity findings for Copper Refinery are stored separately
                cap23 = check_db.get(
                    EvidenceFindingORM, f"find-min-usgs-copper-china-{ref_tag}-cap2023"
                )
                cap24 = check_db.get(
                    EvidenceFindingORM, f"find-min-usgs-copper-china-{ref_tag}-cap2024est"
                )
                assert cap23 is not None and cap23.category == "critical_mineral_capacity"
                assert cap23.claim_type == "official_statistic"
                assert cap24 is not None and cap24.claim_type == "estimate"

                us_prod = check_db.get(
                    EvidenceFindingORM, f"find-min-usgs-lithium-united-states-{mine_tag}-prod2023"
                )
                assert us_prod is not None and us_prod.value_text is None
                assert (
                    check_db.query(AuditEventORM)
                    .filter_by(action="usgs_mcs_ingestion")
                    .count()
                    == 2
                )

            mat = client.get("/api/v1/minerals/matrix")
            assert mat.status_code == 200
            m_data = mat.json()
            # Copper Mine vs Copper Refinery stay separate (never combined!)
            cu_items = [it for it in m_data["items"] if it["mineral_slug"] == "copper"]
            assert len(cu_items) == 2
            cu_mine = next(it for it in cu_items if it["series_type"] == "Mine production")
            cu_ref = next(it for it in cu_items if it["series_type"] == "Refinery production")
            assert cu_mine["top_producer_country"] == "Chile"
            assert cu_mine["world_production_2023_t"] == 22_600_000.0
            assert cu_mine["world_production_2024_est_t"] == 23_000_000.0
            assert cu_ref["top_producer_country"] == "China"
            assert cu_ref["world_production_2023_t"] == 26_500_000.0
            assert cu_ref["world_capacity_2023_t"] == 30_000_000.0
            assert cu_ref["world_capacity_2024_est_t"] == 31_000_000.0

            runs_res = client.get("/api/v1/agents/runs")
            assert runs_res.status_code == 200
            assert any(r["source_mode"] == "usgs_mcs_live" for r in runs_res.json()["items"])
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
