"""Shared Pytest fixtures providing isolated per-test SQLAlchemy databases."""

from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.db.session import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def isolated_test_db(tmp_path: Path) -> Generator[sessionmaker[Session], None, None]:
    """Override FastAPI get_db dependency with a clean temporary SQLite database."""
    db_file = tmp_path / "api_test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_get_db() -> Generator[Session, None, None]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield testing_session_local
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
