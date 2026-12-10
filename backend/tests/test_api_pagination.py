"""Tests for REM-C1-01 — Server-side pagination completeness, filtering & sorting."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.orchestrator import run_shared_intelligence_pipeline
from app.api.routes import _collect_all_findings
from app.db.session import get_db
from app.main import app
from app.models.entities import AgentRunRecordORM, Base
from app.providers.base import MockModelProvider


def _make_isolated_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_path = tmp_path / "pagination_test.db"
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


def test_findings_and_agent_runs_pagination_completeness_and_filters(tmp_path: Path) -> None:
    client, TestingSession = _make_isolated_client(tmp_path)
    try:
        with TestingSession() as db:
            run_shared_intelligence_pipeline(db=db, provider=MockModelProvider())
            run_shared_intelligence_pipeline(db=db, provider=MockModelProvider())
            expected_findings = {f.finding_id for f in _collect_all_findings(db)}
            expected_runs = {r.run_id for r in db.query(AgentRunRecordORM).all()}

        # Walk all pages of findings (page_size=5) and verify zero duplicates & zero omissions
        seen_findings: list[str] = []
        page = 1
        while True:
            resp = client.get(f"/api/v1/findings?page={page}&page_size=5&sort_by=finding_id")
            assert resp.status_code == 200
            body = resp.json()
            assert body["page"] == page
            assert body["page_size"] == 5
            assert body["total"] == len(expected_findings)
            assert body["summary_counts"]["total_all"] == len(expected_findings)
            seen_findings.extend(f["finding_id"] for f in body["items"])
            if not body["has_next"]:
                break
            page += 1

        assert len(seen_findings) == len(expected_findings)
        assert set(seen_findings) == expected_findings

        # finding_ids filter hydrates exact subset cleanly (used by Research Canvas)
        subset_ids = sorted(expected_findings)[:2]
        sub_resp = client.get(
            f"/api/v1/findings?finding_ids={','.join(subset_ids)}&page_size=10"
        )
        assert sub_resp.status_code == 200
        assert {f["finding_id"] for f in sub_resp.json()["items"]} == set(subset_ids)

        # conflicts_only filter works accurately
        conf_resp = client.get("/api/v1/findings?conflicts_only=true")
        assert conf_resp.status_code == 200
        assert conf_resp.json()["total"] == conf_resp.json()["summary_counts"]["conflicts"]
        assert all(f["conflicts"] for f in conf_resp.json()["items"])

        # Enforce max page_size <= 100
        assert client.get("/api/v1/findings?page_size=500").status_code == 422
        assert client.get("/api/v1/agents/runs?page_size=500").status_code == 422

        # Walk all pages of agent_runs (page_size=2) and verify completeness
        seen_runs: list[str] = []
        rpage = 1
        while True:
            rresp = client.get(f"/api/v1/agents/runs?page={rpage}&page_size=2")
            assert rresp.status_code == 200
            rbody = rresp.json()
            assert rbody["total"] == len(expected_runs)
            seen_runs.extend(r["run_id"] for r in rbody["items"])
            if not rbody["has_next"]:
                break
            rpage += 1

        assert len(seen_runs) == len(expected_runs)
        assert set(seen_runs) == expected_runs
    finally:
        app.dependency_overrides.clear()
