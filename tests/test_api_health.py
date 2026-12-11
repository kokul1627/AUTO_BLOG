"""Basic smoke tests for Phase 1 configuration and FastAPI health endpoint."""

from fastapi.testclient import TestClient

from autoblog.api.main import app
from autoblog.config.settings import Settings


def test_configured_providers_hides_secrets() -> None:
    """configured_providers() should only return booleans, never secret strings."""
    settings = Settings(gemini_api_key="super-secret-test-key")
    providers = settings.configured_providers()

    assert providers["gemini"] is True
    assert "super-secret-test-key" not in str(providers)


def test_health_endpoint() -> None:
    """GET /health should return 200 OK with provider availability."""
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "providers" in data
