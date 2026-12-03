"""Integration tests verifying Alembic migrations and idempotent anchor seeding."""

from pathlib import Path

from alembic.config import Config

from alembic import command
from app.db.session import create_session_factory
from app.fixtures.anchor_data import seed_anchor_fixtures
from app.models.entities import (
    AuditEventORM,
    CanonicalEntityORM,
    EntityAliasORM,
    EvidenceFindingORM,
    FinancialScenarioORM,
    OpportunityORM,
    OpportunityScoreORM,
    ProcessRouteORM,
    SourceRecordORM,
    TradeObservationORM,
)


def test_alembic_upgrade_and_idempotent_seed(tmp_path: Path) -> None:
    db_file = tmp_path / "test_industria.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")

    session_factory = create_session_factory(db_url)
    with session_factory() as db:
        seed_anchor_fixtures(db)
        # Run a second time to verify idempotency and deduplication
        seed_anchor_fixtures(db)

        assert db.query(SourceRecordORM).count() == 6
        assert db.query(CanonicalEntityORM).count() == 5
        assert db.query(EntityAliasORM).count() == 14
        assert db.query(OpportunityORM).count() == 3
        assert db.query(OpportunityScoreORM).count() == 3
        assert db.query(EvidenceFindingORM).count() == 6
        assert db.query(TradeObservationORM).count() == 2
        assert db.query(ProcessRouteORM).count() == 3
        assert db.query(FinancialScenarioORM).count() == 1
        assert db.query(AuditEventORM).count() == 3
