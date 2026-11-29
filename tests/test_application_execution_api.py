
from datetime import datetime, timezone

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


class MockExecutionAdapter(ApplicationAdapter):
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


def register_application(client, status="active"):
    response = client.post(
        "/applications",
        json={
            "application_id": "accounting-copilot",
            "name": "AI Accounting Copilot",
            "description": "Accounting AI application.",
            "integration_type": "rest_api",
            "status": status,
        },
    )

    assert response.status_code == 201


def register_use_case(
    client,
    application_id="accounting-copilot",
    use_case_id="accounting-query",
):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "application_id": application_id,
            "name": "Accounting Question Answering",
            "business_objective": (
                "Answer accounting questions using verified knowledge."
            ),
            "risk_level": "medium",
            "evaluation_dataset": "accounting_eval_v1",
            "requires_human_approval": True,
        },
    )

    assert response.status_code == 201


def configure_adapter(monkeypatch):
    registry = AdapterRegistry()
    registry.register(
        "rest_api",
        MockExecutionAdapter,
    )

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        registry,
    )


def execution_payload():
    return {
        "request_id": "request-123",
        "use_case_id": "accounting-query",
        "input": {
            "question": "Explain this transaction.",
        },
        "context": {},
    }


def test_execute_application_request_returns_success(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    register_application(client)
    register_use_case(client)

    response = client.post(
        "/applications/accounting-copilot/execute",
        json=execution_payload(),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["request_id"] == "request-123"
    assert data["status"] == "succeeded"
    assert data["output"] == {
        "answer": "Mock execution completed."
    }
    assert data["latency_ms"] == 25
    assert data["input_tokens"] == 100
    assert data["output_tokens"] == 50
    assert data["cost"] == 0.001


def test_execute_request_returns_404_for_missing_application(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    response = client.post(
        "/applications/missing-app/execute",
        json=execution_payload(),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_execute_request_returns_404_for_missing_use_case(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)
    register_application(client)

    response = client.post(
        "/applications/accounting-copilot/execute",
        json=execution_payload(),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_execute_request_rejects_inactive_application(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    register_application(client, status="inactive")
    register_use_case(client)

    response = client.post(
        "/applications/accounting-copilot/execute",
        json=execution_payload(),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_execute_request_rejects_another_applications_use_case(
    client,
    monkeypatch,
):
    configure_adapter(monkeypatch)

    register_application(client)

    second_application = client.post(
        "/applications",
        json={
            "application_id": "debugging-copilot",
            "name": "AI Debugging Copilot",
            "description": "Debugging AI application.",
            "integration_type": "rest_api",
            "status": "active",
        },
    )

    assert second_application.status_code == 201

    register_use_case(
        client,
        application_id="debugging-copilot",
    )

    response = client.post(
        "/applications/accounting-copilot/execute",
        json=execution_payload(),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_execute_request_returns_503_without_adapter(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        AdapterRegistry(),
    )

    register_application(client)
    register_use_case(client)

    response = client.post(
        "/applications/accounting-copilot/execute",
        json=execution_payload(),
    )

    assert response.status_code == 503

    data = response.json()

    assert data["error"]["code"] == "HTTP_ERROR"
    assert "No execution adapter" in data["error"]["message"]


def test_execute_request_rejects_invalid_request(
    client,
):
    response = client.post(
        "/applications/accounting-copilot/execute",
        json={
            "request_id": "",
            "use_case_id": "accounting-query",
            "input": {},
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
