"""Tests for Agent 6 Milestone 6.1: USGS MCS Vertical Slice."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.connectors.usgs_mcs import parse_usgs_mcs_csv, parse_usgs_numeric_token
from app.db.session import get_db
from app.main import app
from app.models.entities import AuditEventORM, Base, EvidenceFindingORM

_SAMPLE_USGS_CSV = (
    "\ufeffSOURCE,COMMODITY,COUNTRY,TYPE,UNIT_MEAS,PROD_2023,PROD_EST_ 2024,PROD_NOTES,"
    "CAP_2023,CAP_EST_ 2024,CAP_NOTES,RESERVES_2024,RESERVE_NOTES\n"
    'MCS2025,Lithium ,United States,Mine production,"metric tons",,,, , , ,1800000,"W for 23-24"\n'
    'MCS2025,Lithium ,United States,Mine production,"metric tons",W,W,W for 23-24,,,,1800000,\n'
    'MCS2025,Lithium ,Australia,Mine production,"thousand metric tons",91.7,88.0,,,,,7000,\n'
    'MCS2025,Lithium ,Brazil,Mine production,"metric tons",5260e,10000,'
    'estimated 2023,,,,390000,\n'
    'MCS2025,Lithium ,World total (rounded),Mine production,"metric tons",'
    '180000,240000,,,,,30000000,\n'
    'MCS2025,Cobalt,India,Mine production,"metric tons",—,—,,,,,NA,NA\n'
    'MCS2025,Cobalt,Congo (Kinshasa),Mine production,"metric tons",175000,220000,,,,,6000000,\n'
    'MCS2025,Cobalt,World total (rounded),Mine production,"metric tons",'
    '238000,290000,,,,,11000000,\n'
    'MCS2025,Tungsten,Unknown,Mine production,"metric tons",XX,NA,,,,,XX,\n'
)


def test_usgs_special_tokens_and_unit_normalization() -> None:
    """Verify W, XX, NA, e, and em-dash never become 0 and units normalize to tonnes."""
    w_tok = parse_usgs_numeric_token("W")
    xx_tok = parse_usgs_numeric_token("XX")
    na_tok = parse_usgs_numeric_token("NA")
    dash_tok = parse_usgs_numeric_token("—")
    est_tok = parse_usgs_numeric_token("5,260e", "estimated 2023")

    assert w_tok.value is None and w_tok.token_flag == "withheld_W"
    assert xx_tok.value is None and xx_tok.token_flag == "not_applicable_XX"
    assert na_tok.value is None and na_tok.token_flag == "not_available_NA"
    assert dash_tok.value is None and dash_tok.token_flag == "zero_dash"
    assert est_tok.value == 5260.0 and est_tok.is_estimated is True

    rows, total = parse_usgs_mcs_csv(_SAMPLE_USGS_CSV, strategic_only=True)
    assert total == 9
    assert len(rows) == 9
    aus = next(r for r in rows if r.country == "Australia")
    assert aus.prod_2023_tonnes == 91_700.0  # 91.7 thousand metric tons
    assert aus.reserves_2024_tonnes == 7_000_000.0


def test_usgs_ingestion_idempotency_and_matrix_api(tmp_path: Path) -> None:
    """Verify idempotent USGS ingestion, separation of reserves/production, and matrix API."""
    db_file = tmp_path / "usgs.db"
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
            body1 = res1.json()
            assert body1["error"] is None
            assert body1["rows_parsed"] == 9
            assert body1["withheld_count"] >= 4
            first_upserted = body1["findings_upserted"]
            assert first_upserted > 0

            # Second identical run must be strictly idempotent (same row count in DB)
            res2 = client.post(
                "/api/v1/ingestion/minerals/usgs-sync",
                json={"strategic_only": True, "csv_text": _SAMPLE_USGS_CSV},
            )
            assert res2.status_code == 201
            with session_local() as check_db:
                db_count = check_db.query(EvidenceFindingORM).count()
                assert db_count == first_upserted
                assert (
                    check_db.query(AuditEventORM).filter_by(action="usgs_mcs_ingestion").count()
                    == 2
                )
                us_prod = check_db.get(
                    EvidenceFindingORM,
                    "find-min-usgs-lithium-united-states-mine-product-prod2023",
                )
                assert us_prod is not None
                assert us_prod.value_text is None  # W never converted to zero
                assert us_prod.status == "needs_validation"

                brazil_prod = check_db.get(
                    EvidenceFindingORM,
                    "find-min-usgs-lithium-brazil-mine-product-prod2023",
                )
                assert brazil_prod is not None
                assert brazil_prod.claim_type == "estimate"

            mat = client.get("/api/v1/minerals/matrix")
            assert mat.status_code == 200
            m_data = mat.json()
            assert m_data["mineral_count"] == 3  # lithium, cobalt, tungsten

            runs_res = client.get("/api/v1/agents/runs")
            assert runs_res.status_code == 200
            assert any(r["source_mode"] == "usgs_mcs_live" for r in runs_res.json())
            li = next(it for it in m_data["items"] if it["mineral_slug"] == "lithium")
            assert li["world_production_2023_t"] == 180_000.0
            assert li["world_reserves_2024_t"] == 30_000_000.0
            assert li["top_producer_country"] == "Australia"
            assert li["india_production_2023_t"] is None
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
