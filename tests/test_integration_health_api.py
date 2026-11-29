
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.integrations.base import ApplicationAdapter
from app.integrations.registry import AdapterRegistry
from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)
from app.main import app
from app.services import integration_service


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


class MockHealthAdapter(ApplicationAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        return ApplicationExecutionResponse(
            request_id=request.request_id,
            status="succeeded",
            output={"result": "ok"},
            latency_ms=5,
        )

    async def health_check(self) -> ApplicationHealthResponse:
        return ApplicationHealthResponse(
            status="healthy",
            application_version="1.0.0",
            checked_at=datetime.now(timezone.utc),
            details={"service": "available"},
        )


def register_test_application(client):
    payload = {
        "application_id": "health-test-app",
        "name": "Health Test Application",
        "description": "Application for health endpoint tests.",
        "application_version": "1.0.0",
        "contract_version": "1.0",
        "integration_type": "rest_api",
        "capabilities": ["health_check"],
        "status": "registered",
        "metadata": {},
    }

    response = client.post("/applications", json=payload)

    assert response.status_code == 201


def test_application_health_returns_health_response(
    client,
    monkeypatch,
):
    register_test_application(client)

    registry = AdapterRegistry()
    registry.register("rest_api", MockHealthAdapter)

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        registry,
    )

    response = client.get(
        "/applications/health-test-app/health"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"
    assert data["application_version"] == "1.0.0"
    assert data["details"]["service"] == "available"
    assert "checked_at" in data


def test_application_health_returns_404_for_missing_application(
    client,
):
    response = client.get(
        "/applications/missing-health-app/health"
    )

    assert response.status_code == 404



def test_application_health_returns_503_for_unsupported_integration(
    client,
    monkeypatch,
):
    register_test_application(client)

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        AdapterRegistry(),
    )

    response = client.get(
        "/applications/health-test-app/health"
    )

    assert response.status_code == 503

    data = response.json()

    assert data["error"]["code"] == "HTTP_ERROR"
    assert "No health-check adapter" in data["error"]["message"]
