"""Tests for Milestone 6.2A — IBM Indian Mineral Data Ingestion Foundation."""

from __future__ import annotations

import base64
import io
from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook
from pypdf import PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.connectors.ibm_minerals import (
    extract_ibm_pdf_bytes,
    parse_ibm_numeric_and_unit,
    parse_indian_reporting_period,
    validate_unfc_and_stage,
)
from app.db.session import get_db
from app.main import app
from app.models.entities import Base, EvidenceFindingORM, SourceRecordORM


def _make_isolated_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_path = tmp_path / "agent6_ibm_test.db"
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


def test_ibm_fy_period_parsing_and_cy_guard() -> None:
    assert parse_indian_reporting_period("FY2023-24").normalized_period == "FY2023-24"
    assert parse_indian_reporting_period("2023-24").normalized_period == "FY2023-24"
    assert parse_indian_reporting_period("FY24").normalized_period == "FY2023-24"
    nmi = parse_indian_reporting_period("as on 01.04.2020")
    assert nmi.normalized_period == "as_on_2020-04-01"
    assert nmi.period_type == "nmi_inventory_date"

    cy = parse_indian_reporting_period("CY2024")
    assert cy.period_type == "ambiguous"
    assert cy.warning is not None


def test_ibm_unfc_reserve_safeguards_and_unit_basis_separation() -> None:
    # 111 is valid reserve
    st, rev, warns = validate_unfc_and_stage(
        stage="recoverable_reserve",
        unfc_code="111",
        unfc_e="E1",
        unfc_f="F1",
        unfc_g="G1",
    )
    assert st == "recoverable_reserve"
    assert rev is False
    assert warns == []

    # 333 resource claiming recoverable_reserve must be flagged for manual review
    _, rev_bad, warns_bad = validate_unfc_and_stage(
        stage="recoverable_reserve",
        unfc_code="333",
        unfc_e=None,
        unfc_f=None,
        unfc_g="G3",
    )
    assert rev_bad is True
    assert any("UNFC safeguard" in w for w in warns_bad)

    # Unit normalization preserves ore_tonnes vs contained_metal_tonnes separately
    ore = parse_ibm_numeric_and_unit(
        raw_value="2,450",
        raw_unit="'000 tonnes",
        material_basis="ore_tonnes",
    )
    assert ore.normalized_value_tonnes == 2_450_000.0
    assert ore.normalized_unit == "ore_tonnes"

    metal = parse_ibm_numeric_and_unit(
        raw_value="35,200",
        raw_unit="tonnes",
        material_basis="contained_metal_tonnes",
    )
    assert metal.normalized_value_tonnes == 35_200.0
    assert metal.normalized_unit == "contained_metal_tonnes"

    # Missing/suppressed tokens stay NULL, never zero
    for tok in ["W", "NA", "XX", "-", ""]:
        res = parse_ibm_numeric_and_unit(
            raw_value=tok,
            raw_unit="tonnes",
            material_basis="ore_tonnes",
        )
        assert res.normalized_value_tonnes is None
        assert res.is_suppressed_or_missing is True


def test_ibm_scanned_and_malformed_pdf_route_to_manual_review() -> None:
    buf = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    writer.write(buf)
    scanned = extract_ibm_pdf_bytes(
        pdf_bytes=buf.getvalue(),
        source_key="src-reg-ibm-myb",
        document_title="Scanned IMYB Copper Chapter.pdf",
        source_url="https://ibm.gov.in/IBMPortal/pages/Indian_Minerals_Yearbook",
        publication_year=2024,
    )
    assert scanned.extraction_status == "manual_review_required"
    assert scanned.records == []
    assert any("Scanned" in w for w in scanned.warnings)

    malformed = extract_ibm_pdf_bytes(
        pdf_bytes=b"%PDF-corrupt-bytes",
        source_key="src-reg-ibm-myb",
        document_title="Broken.pdf",
        source_url="https://ibm.gov.in/IBMPortal/pages/Indian_Minerals_Yearbook",
        publication_year=2024,
    )
    assert malformed.extraction_status == "manual_review_required"
    assert any("Malformed PDF" in w for w in malformed.warnings)


def test_ibm_api_ingestion_idempotency_changed_doc_and_usgs_isolation(
    tmp_path: Path,
) -> None:
    client, TestingSession = _make_isolated_client(tmp_path)
    try:
        csv_v1 = (
            "mineral,stage,geography,reporting_period,value,unit,"
            "material_basis,unfc_code,page_number,table_identifier\n"
            "Copper,mine_production,India - Madhya Pradesh,FY2023-24,"
            "2500,'000 tonnes,ore_tonnes,,14,Table 5\n"
            "Natural Graphite,recoverable_reserve,India - Odisha,as on 01.04.2020,"
            "420,'000 tonnes,ore_tonnes,111,8,NMI Table 2\n"
            "Copper,mine_production,India - Rajasthan,FY2023-24,"
            "W,tonnes,ore_tonnes,,14,Table 5\n"
            "Other minerals,mine_production,India,FY2023-24,"
            "100,tonnes,unspecified,,15,Table 6\n"
        )
        payload = {
            "source_key": "src-reg-ibm-myb",
            "document_title": "IMYB 2024 Copper & Graphite Fixture",
            "publication_year": 2024,
            "csv_text": csv_v1,
        }
        res1 = client.post("/api/v1/ingestion/minerals/ibm-import", json=payload)
        assert res1.status_code == 201
        b1 = res1.json()
        assert b1["rows_extracted"] == 3
        assert b1["rows_rejected"] == 1
        assert b1["extraction_status"] == "partial"
        assert b1["is_illustrative"] is False
        assert any("ambiguous_mineral_mapping" in r for r in b1["rejected_reasons"])

        # Second identical import must be idempotent (0 duplicates)
        res2 = client.post("/api/v1/ingestion/minerals/ibm-import", json=payload)
        assert res2.status_code == 201
        b2 = res2.json()
        assert b2["document_changed"] is False
        assert b2["source_id"] == b1["source_id"]

        # Changed document hash triggers document_changed=True & preserves prior SourceRecordORM
        csv_v2 = (
            csv_v1
            + "Bauxite,mine_production,India - Odisha,FY2023-24,"
            "12000,'000 tonnes,ore_tonnes,,22,Table 9\n"
        )
        res3 = client.post(
            "/api/v1/ingestion/minerals/ibm-import",
            json={**payload, "csv_text": csv_v2},
        )
        assert res3.status_code == 201
        b3 = res3.json()
        assert b3["document_changed"] is True
        assert b3["source_id"] != b1["source_id"]

        # Check status endpoint & database integrity
        status_resp = client.get("/api/v1/minerals/india-status")
        assert status_resp.status_code == 200
        status_json = status_resp.json()
        src_map = {s["source_key"]: s for s in status_json["sources"]}
        assert src_map["src-reg-ibm-myb"]["source_status"] == "IMPORT_BASED"
        assert src_map["src-reg-ibm-nmi"]["source_status"] == "IMPORT_BASED"
        assert status_json["needs_validation_count"] == status_json["total_ibm_findings"]

        # Verify USGS matrix remains isolated (0 USGS rows overwritten or invented)
        usgs_matrix = client.get("/api/v1/minerals/matrix")
        assert usgs_matrix.status_code == 200
        assert usgs_matrix.json()["mineral_count"] == 0

        with TestingSession() as db:
            assert db.get(SourceRecordORM, b1["source_id"]) is not None
            assert db.get(SourceRecordORM, b3["source_id"]) is not None
            suppressed = [
                f
                for f in db.query(EvidenceFindingORM)
                .filter(EvidenceFindingORM.finding_id.like("find-ibm-%"))
                .all()
                if "Rajasthan" in f.geography
            ]
            assert len(suppressed) == 1
            assert suppressed[0].value_text is None
            assert "Table 5" in suppressed[0].evidence_excerpt_or_location
            assert "page=14" in suppressed[0].evidence_excerpt_or_location
    finally:
        app.dependency_overrides.clear()


def test_ibm_xlsx_import_endpoint(tmp_path: Path) -> None:
    client, _ = _make_isolated_client(tmp_path)
    try:
        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "NMI_2020"
        ws.append(
            [
                "mineral",
                "stage",
                "geography",
                "reporting_period",
                "value",
                "unit",
                "material_basis",
                "unfc_code",
            ]
        )
        ws.append(
            [
                "Manganese",
                "classified_resource",
                "India - Odisha",
                "as on 01.04.2020",
                1500,
                "'000 tonnes",
                "ore_tonnes",
                "332",
            ]
        )
        buf = io.BytesIO()
        wb.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        res = client.post(
            "/api/v1/ingestion/minerals/ibm-import",
            json={
                "source_key": "src-reg-ibm-nmi",
                "document_title": "NMI 2020 Manganese Fixture.xlsx",
                "publication_year": 2021,
                "xlsx_base64": b64,
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert body["extraction_method"] == "xlsx_structured"
        assert body["findings_upserted"] == 1
    finally:
        app.dependency_overrides.clear()
