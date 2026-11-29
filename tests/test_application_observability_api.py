
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.integrations.base import ApplicationAdapter
from app.integrations.registry import AdapterRegistry
from app.main import app
from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)
from app.services import integration_service


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


class MockObservabilityAdapter(ApplicationAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        return ApplicationExecutionResponse(
            request_id=request.request_id,
            status="succeeded",
            output={"answer": "Mock execution completed."},
            latency_ms=25,
            input_tokens=100,
            output_tokens=50,
            cost=0.001,
        )

    async def health_check(self) -> ApplicationHealthResponse:
        return ApplicationHealthResponse(
            status="healthy",
            application_version="1.0.0",
            checked_at=datetime.now(timezone.utc),
        )


def register_application(client):
    response = client.post(
        "/applications",
        json={
            "application_id": "observability-test-app",
            "name": "Observability Test Application",
            "description": "Application for observability API tests.",
            "integration_type": "rest_api",
            "status": "active",
        },
    )

    assert response.status_code == 201


def register_use_case(
    client,
    use_case_id="observability-test-case",
):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "application_id": "observability-test-app",
            "name": "Observability Test Use Case",
            "business_objective": "Test execution observability.",
            "risk_level": "low",
            "evaluation_dataset": "observability_test_v1",
            "requires_human_approval": True,
        },
    )

    assert response.status_code == 201


def configure_adapter(monkeypatch):
    registry = AdapterRegistry()
    registry.register(
        "rest_api",
        MockObservabilityAdapter,
    )

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        registry,
    )


def execute_request(
    client,
    request_id,
    use_case_id="observability-test-case",
):
    response = client.post(
        "/applications/observability-test-app/execute",
        json={
            "request_id": request_id,
            "use_case_id": use_case_id,
            "input": {"question": "Test observability."},
            "context": {},
        },
    )

    assert response.status_code == 200


def test_observability_returns_execution_metrics(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    register_application(client)
    register_use_case(client)

    execute_request(client, "observability-request-1")
    execute_request(client, "observability-request-2")

    response = client.get(
        "/applications/observability-test-app/observability"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["application_id"] == "observability-test-app"
    assert data["total_executions"] == 2
    assert data["successful_executions"] == 2
    assert data["failed_executions"] == 0
    assert data["success_rate"] == 1.0
    assert data["failure_rate"] == 0.0
    assert data["average_latency_ms"] == 25
    assert data["max_latency_ms"] == 25
    assert data["total_input_tokens"] == 200
    assert data["total_output_tokens"] == 100
    assert data["total_cost"] == 0.002


def test_observability_filters_by_use_case(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    register_application(client)
    register_use_case(client)
    register_use_case(client, "another-test-case")

    execute_request(
        client,
        "observability-request-1",
        "observability-test-case",
    )
    execute_request(
        client,
        "observability-request-2",
        "another-test-case",
    )

    response = client.get(
        "/applications/observability-test-app/observability",
        params={"use_case_id": "observability-test-case"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_executions"] == 1
    assert data["use_case_id"] == "observability-test-case"


def test_observability_returns_zero_metrics_for_empty_time_range(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    register_application(client)
    register_use_case(client)

    execute_request(client, "observability-request-1")

    future_time = (
        datetime.now(timezone.utc) + timedelta(days=30)
    ).isoformat()

    response = client.get(
        "/applications/observability-test-app/observability",
        params={
            "start_time": future_time,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_executions"] == 0
    assert data["successful_executions"] == 0
    assert data["failed_executions"] == 0
    assert data["success_rate"] == 0
    assert data["failure_rate"] == 0


def test_observability_returns_404_for_missing_application(
    client,
):
    response = client.get(
        "/applications/missing-observability-app/observability"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_observability_rejects_invalid_time_range(
    client,
):
    start_time = datetime(
        2026, 11, 20, 15, 0, tzinfo=timezone.utc
    )
    end_time = datetime(
        2026, 11, 20, 14, 0, tzinfo=timezone.utc
    )

    response = client.get(
        "/applications/observability-test-app/observability",
        params={
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
        },
    )

    assert response.status_code == 422
