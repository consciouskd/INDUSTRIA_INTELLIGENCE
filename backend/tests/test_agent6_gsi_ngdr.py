"""Tests for Milestone 6.2C — GSI/NGDR Manual MERT Importer & India-vs-USGS Dossier."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.entities import Base, CanonicalEntityORM, EvidenceFindingORM


def _make_isolated_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_path = tmp_path / "agent6_62c_test.db"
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


def test_gsi_ngdr_manual_mert_import_and_india_vs_usgs_dossier(tmp_path: Path) -> None:
    client, TestingSession = _make_isolated_client(tmp_path)
    try:
        # 1. Valid GSI/NGDR MERT G3 exploration import with district/coords
        res = client.post(
            "/api/v1/ingestion/minerals/gsi-ngdr-import",
            json={
                "mineral": "Lithium",
                "block_or_deposit_name": "Salal-Haimana Block",
                "state": "Jammu and Kashmir",
                "district": "Reasi",
                "exploration_stage": "G3",
                "unfc_code": "333",
                "report_reference": "GSI-MERT-FS-2022-23-JNK",
                "publication_date": "2023-02-09",
                "tonnage_value": 5.9,
                "tonnage_unit": "million tonnes",
                "material_basis": "ore_tonnes",
                "assay_grade_text": "Inferred lithium resource (G3)",
                "latitude": 33.15,
                "longitude": 74.82,
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert body["stage_category"] == "indian_mineral_resource"
        assert body["normalized_tonnes"] == 5_900_000.0
        assert body["normalized_unit"] == "ore_tonnes"
        assert body["status"] == "needs_validation"
        assert body["cluster_entity_id"] is not None
        assert any("NOT an economically recoverable Reserve" in w for w in body["warnings"])

        # 2. Suppressed tonnage + UNFC 111 safeguard on NGDR stays indian_mineral_resource
        res_w = client.post(
            "/api/v1/ingestion/minerals/gsi-ngdr-import",
            json={
                "mineral": "Tungsten",
                "block_or_deposit_name": "Degana Prospect",
                "state": "Rajasthan",
                "exploration_stage": "G4",
                "unfc_code": "111",
                "report_reference": "GSI-MERT-RAJ-2024",
                "tonnage_value": "W",
                "tonnage_unit": "tonnes",
                "material_basis": "ore_tonnes",
            },
        )
        assert res_w.status_code == 201
        w_body = res_w.json()
        assert w_body["stage_category"] == "indian_mineral_resource"
        assert w_body["normalized_tonnes"] is None
        assert any("Reserve code" in w for w in w_body["warnings"])

        # 3. Ambiguous mineral rejected cleanly
        bad_res = client.post(
            "/api/v1/ingestion/minerals/gsi-ngdr-import",
            json={
                "mineral": "Unknown Industrial Earth",
                "block_or_deposit_name": "X",
                "state": "Odisha",
                "exploration_stage": "G4",
                "report_reference": "MERT-BAD",
            },
        )
        assert bad_res.status_code == 422

        # 4. Status endpoint returns 12-mineral India vs USGS dossier
        st_resp = client.get("/api/v1/minerals/india-status")
        assert st_resp.status_code == 200
        st = st_resp.json()
        assert st["gsi_ngdr_reports_count"] == 2
        dossier = {d["mineral_slug"]: d for d in st["india_vs_usgs_dossier"]}
        assert len(dossier) == 12
        assert dossier["lithium"]["indian_resource_findings_count"] == 1
        assert dossier["lithium"]["indian_reserve_findings_count"] == 0
        assert dossier["tungsten"]["indian_resource_findings_count"] == 1

        with TestingSession() as db:
            assert db.get(CanonicalEntityORM, body["cluster_entity_id"]) is not None
            f_w = db.get(EvidenceFindingORM, w_body["finding_id"])
            assert f_w is not None
            assert f_w.value_text is None
    finally:
        app.dependency_overrides.clear()
