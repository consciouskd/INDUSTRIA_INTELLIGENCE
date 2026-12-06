"""Live PostgreSQL persistence, transaction rollback, and restart integration tests."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from app.agents.import_intelligence import (
    SNAPSHOT_SOURCES,
    build_snapshot_observations,
    run_import_intelligence_agent,
)
from app.core.config import get_settings
from app.db.session import create_session_factory
from app.models.entities import AgentRunRecordORM, EvidenceFindingORM, TradeObservationORM
from app.providers.base import MockModelProvider
from app.schemas.domain import AgentRunRecordSchema, AuditEventSchema
from app.services.import_flows import build_import_flows
from app.services.trade_store import (
    load_agent_runs_from_db,
    load_findings_from_db,
    persist_import_agent_batch,
)


def _get_postgres_factory_or_skip():
    url = get_settings().database_url
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL is not configured for PostgreSQL.")
    factory = create_session_factory(url)
    try:
        with factory() as db:
            db.execute(text("SELECT 1"))
    except OperationalError:
        factory.kw["bind"].dispose()
        pytest.skip("PostgreSQL container is not reachable.")
    return factory


def test_postgres_transaction_rollback_leaves_no_partial_rows() -> None:
    factory = _get_postgres_factory_or_skip()
    try:
        with factory() as db:
            before_runs = db.query(AgentRunRecordORM).count()
            obs = build_snapshot_observations(periods=["FY26-H1"], hs_codes=["85076000"])
            now = datetime.now(UTC)

            # Force IntegrityError by passing an invalid FK source_id on observation
            bad_obs = [obs[0].model_copy(update={"source_id": "nonexistent-src-fk"})]
            run_rec = AgentRunRecordSchema(
                run_id="run-rollback-test",
                agent_id="import_intelligence",
                agent_name="Import Intelligence",
                charter_summary="Rollback test",
                status="completed",
                started_at=now,
                finished_at=now,
                duration_ms=1,
                provider_used="mock",
                source_mode="curated_snapshot",
                observations_ingested=1,
                findings_emitted=0,
                warnings=[],
                audit_event_id="aud-rollback-test",
                is_illustrative=True,
            )
            audit_evt = AuditEventSchema(
                event_id="aud-rollback-test",
                entity_type="agent_run",
                entity_id="run-rollback-test",
                action="test",
                actor="pytest",
                detail="rollback test",
                created_at=now,
            )

            with pytest.raises(IntegrityError):
                persist_import_agent_batch(
                    db=db,
                    sources=[],
                    observations=bad_obs,
                    findings=[],
                    run_record=run_rec,
                    audit_event=audit_evt,
                )

            assert db.query(AgentRunRecordORM).count() == before_runs
            assert db.get(AgentRunRecordORM, "run-rollback-test") is None
    finally:
        factory.kw["bind"].dispose()


def test_postgres_agent_run_idempotency_and_restart_persistence() -> None:
    factory_1 = _get_postgres_factory_or_skip()
    provider = MockModelProvider()
    try:
        with factory_1() as db1:
            initial_runs = (
                db1.query(AgentRunRecordORM).filter_by(agent_id="import_intelligence").count()
            )
            r1 = run_import_intelligence_agent(provider=provider, db=db1)
            obs_after_r1 = (
                db1.query(TradeObservationORM)
                .filter(
                    TradeObservationORM.is_illustrative.is_(True),
                    TradeObservationORM.origin_country != "World (Total)",
                )
                .count()
            )
            r2 = run_import_intelligence_agent(provider=provider, db=db1)
            assert r1.run_id != r2.run_id
            obs_count = (
                db1.query(TradeObservationORM)
                .filter(
                    TradeObservationORM.is_illustrative.is_(True),
                    TradeObservationORM.origin_country != "World (Total)",
                )
                .count()
            )
            find_count = (
                db1.query(EvidenceFindingORM).filter_by(agent_id="import_intelligence").count()
            )
            assert obs_after_r1 == obs_count == 14
            assert find_count >= 7
    finally:
        factory_1.kw["bind"].dispose()

    # Simulate backend restart with a brand-new engine & session factory
    factory_2 = _get_postgres_factory_or_skip()
    try:
        with factory_2() as db2:
            runs = load_agent_runs_from_db(db2, agent_id="import_intelligence")
            findings = load_findings_from_db(db2, agent_id="import_intelligence")
            flows = build_import_flows(period="FY26-H1", db=db2)

            assert len(runs) == initial_runs + 2
            assert any(r.run_id == r1.run_id for r in runs)
            assert any(r.run_id == r2.run_id for r in runs)
            assert len(findings) >= 7
            assert len(flows.observations) == 10
            assert len(SNAPSHOT_SOURCES) == 1
    finally:
        factory_2.kw["bind"].dispose()
