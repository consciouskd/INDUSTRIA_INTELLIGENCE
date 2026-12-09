"""Tests for Milestone 6.2B — NCMM, Auction Block (CL vs ML) & KABIL Governance."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.entities import Base, EvidenceFindingORM


def _make_isolated_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_path = tmp_path / "agent6_62b_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db() -> Generator:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSession


def test_ncmm_policy_auction_blocks_and_kabil_governance(tmp_path: Path) -> None:
    client, TestingSession = _make_isolated_client(tmp_path)
    try:
        # 1. NCMM policy parsing via policy_ingestion.py
        pol_res = client.post(
            "/api/v1/ingestion/policy/parse",
            json={
                "authority": "MINISTRY_OF_MINES",
                "instrument_type": "ncmm",
                "title": "National Critical Mineral Mission (NCMM) Framework FY25-FY31",
                "notification_ref": "F.No. 16/NCMM/2025-Mines",
                "source_url": "https://mines.gov.in/",
                "effective_date": "2025-01-29",
                "document_text": (
                    "Cabinet approved NCMM with an outlay of ₹16,300 crore including "
                    "₹1,500 crore incentive for critical mineral recycling covering "
                    "HS 28369100 and HS 28220010."
                ),
            },
        )
        assert pol_res.status_code == 201
        pol_body = pol_res.json()
        assert pol_body["regulation"]["authority"] == "MINISTRY_OF_MINES"
        assert pol_body["regulation"]["review_status"] == "needs_validation"
        assert any("16,300" in r for r in pol_body["extracted_rates"])

        # 2. Composite Licence (CL, G3) block must stay exploration-stage resource
        cl_res = client.post(
            "/api/v1/ingestion/minerals/auction-block",
            json={
                "mineral": "Lithium",
                "block_name": "Korba Lithium & REE Block",
                "state": "Chhattisgarh",
                "tranche": "Tranche-III",
                "licence_type": "CL",
                "exploration_stage": "G3",
                "auction_status": "preferred_bidder_selected",
                "preferred_bidder": "Maiki South Mining Pvt Ltd",
            },
        )
        assert cl_res.status_code == 201
        cl_body = cl_res.json()
        assert cl_body["stage_category"] == "indian_mineral_resource"
        assert cl_body["status"] == "needs_validation"
        assert any("exploration-stage only" in w for w in cl_body["warnings"])

        # 3. Mining Lease (ML, G2) block records auction block without fabricating tonnage
        ml_res = client.post(
            "/api/v1/ingestion/minerals/auction-block",
            json={
                "mineral": "Graphite",
                "block_name": "Titlagarh Graphite Block",
                "state": "Odisha",
                "tranche": "Tranche-I",
                "licence_type": "ML",
                "exploration_stage": "G2",
                "auction_status": "awarded",
            },
        )
        assert ml_res.status_code == 201
        assert ml_res.json()["stage_category"] == "indian_mineral_auction_block"

        # Ambiguous mineral rejected cleanly
        bad_res = client.post(
            "/api/v1/ingestion/minerals/auction-block",
            json={
                "mineral": "Other unspecified minerals",
                "block_name": "Test",
                "state": "Odisha",
                "tranche": "Tranche-I",
                "licence_type": "CL",
                "exploration_stage": "G4",
                "auction_status": "notified",
            },
        )
        assert bad_res.status_code == 422

        # 4. KABIL overseas disclosure via filings/import
        kabil_res = client.post(
            "/api/v1/ingestion/filings/import",
            json={
                "filing_authority": "kabil_disclosure",
                "entity_name": "KABIL",
                "reference_code": "KABIL-CAMYEN-2024",
                "title": "KABIL & CAMYEN SE Lithium Brine Exploration Agreement (Catamarca)",
                "document_url": "https://kabilindia.in/",
                "publication_date": "2024-01-15",
                "excerpt": (
                    "KABIL signed exploration & development agreement with CAMYEN SE for "
                    "5 lithium brine blocks covering ~15,703 hectares in Catamarca, Argentina."
                ),
                "numeric_value": 200,
                "unit": "INR_crore_commitment",
                "entity_ids": ["ent-mat-usgs-lithium"],
                "access_mechanism": "document_parse",
            },
        )
        assert kabil_res.status_code == 201
        kabil_body = kabil_res.json()
        assert kabil_body["finding"]["category"] == "kabil_overseas_mineral_disclosure"
        assert kabil_body["finding"]["claim_type"] == "company_claim"
        assert kabil_body["finding"]["status"] == "needs_validation"

        # 5. India status endpoint summarizes NCMM policies, auction blocks & KABIL
        status_resp = client.get("/api/v1/minerals/india-status")
        assert status_resp.status_code == 200
        st = status_resp.json()
        assert st["ncmm_policies_count"] == 1
        assert st["auction_blocks_count"] == 2
        assert st["kabil_disclosures_count"] == 1

        with TestingSession() as db:
            f_cl = db.get(EvidenceFindingORM, cl_body["finding_id"])
            assert f_cl is not None
            assert f_cl.value_text is None
            assert f_cl.status == "needs_validation"
    finally:
        app.dependency_overrides.clear()
