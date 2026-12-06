"""Smoke tests for Phase 0 Milestone 0.1 backend foundation."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import BACKEND_ENV_PATH, ROOT_ENV_PATH, Settings
from app.main import app
from app.providers.base import MockModelProvider

client = TestClient(app)


def test_health_endpoint_boots_without_paid_keys() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["spec_version"] == "1.1"
    assert payload["data_mode"] == "illustrative_fixture"
    assert payload["ai_provider"]["provider"] == "mock"
    assert payload["ai_provider"]["paid_api_required"] is False


def test_system_status_v1_endpoint() -> None:
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    assert response.json()["app_name"] == "INDUSTRIA INTELLIGENCE"


def test_mock_provider_deterministic_summarise() -> None:
    provider = MockModelProvider()
    summary = provider.summarise_evidence("one two three four five", max_words=3)
    assert summary == "one two three..."


def test_settings_supports_root_and_backend_env_precedence(tmp_path: Path) -> None:
    assert ROOT_ENV_PATH.name == ".env"
    assert BACKEND_ENV_PATH.name == ".env"
    assert BACKEND_ENV_PATH.parent.name == "backend"

    root_env = tmp_path / "root.env"
    backend_env = tmp_path / "backend.env"
    root_env.write_text("APP_NAME=ROOT_APP\n", encoding="utf-8")
    backend_env.write_text("UN_COMTRADE_SUBSCRIPTION_KEY=sub-from-backend\n", encoding="utf-8")

    loaded = Settings(_env_file=(str(root_env), str(backend_env)))
    assert loaded.app_name == "ROOT_APP"
    assert loaded.un_comtrade_subscription_key is not None
    assert loaded.un_comtrade_subscription_key.get_secret_value() == "sub-from-backend"
