"""Smoke tests for Phase 0 Milestone 0.1 backend foundation."""

from fastapi.testclient import TestClient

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
