
from datetime import datetime, timezone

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


class MockHistoryAdapter(ApplicationAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        if request.request_id.startswith("failed"):
            return ApplicationExecutionResponse(
                request_id=request.request_id,
                status="failed",
                error_code="MOCK_FAILURE",
                error_message="Mock execution failure.",
                latency_ms=15,
            )

        return ApplicationExecutionResponse(
            request_id=request.request_id,
            status="succeeded",
            output={"answer": "Execution completed."},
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


def register_adapter(monkeypatch):
    registry = AdapterRegistry()
    registry.register("rest_api", MockHistoryAdapter)

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        registry,
    )


def register_application(client, application_id):
    response = client.post(
        "/applications",
        json={
            "application_id": application_id,
            "name": application_id,
            "description": "Test application.",
            "integration_type": "rest_api",
            "status": "active",
        },
    )

    assert response.status_code == 201


def register_use_case(client, application_id, use_case_id):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "application_id": application_id,
            "name": "Test use case",
            "business_objective": "Test application execution.",
            "risk_level": "medium",
            "evaluation_dataset": "test_dataset",
            "requires_human_approval": True,
        },
    )

    assert response.status_code == 201


def execute_request(client, request_id, use_case_id):
    return client.post(
        "/applications/accounting-copilot/execute",
        json={
            "request_id": request_id,
            "use_case_id": use_case_id,
            "input": {
                "question": "Test question",
            },
            "context": {},
        },
    )


def setup_application(client, monkeypatch):
    register_adapter(monkeypatch)

    register_application(client, "accounting-copilot")
    register_use_case(
        client,
        "accounting-copilot",
        "accounting-query",
    )


def test_execution_history_returns_empty_list_for_new_application(
    monkeypatch,
):
    with TestClient(app) as client:
        register_application(client, "accounting-copilot")

        response = client.get(
            "/applications/accounting-copilot/executions"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["items"] == []
        assert data["total"] == 0
        assert data["limit"] == 50
        assert data["offset"] == 0


def test_execution_history_contains_successful_execution(
    monkeypatch,
):
    with TestClient(app) as client:
        setup_application(client, monkeypatch)

        execution = execute_request(
            client,
            "success-001",
            "accounting-query",
        )

        assert execution.status_code == 200

        response = client.get(
            "/applications/accounting-copilot/executions"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert len(data["items"]) == 1

        record = data["items"][0]

        assert record["request_id"] == "success-001"
        assert record["application_id"] == "accounting-copilot"
        assert record["use_case_id"] == "accounting-query"
        assert record["status"] == "succeeded"
        assert record["latency_ms"] >= 0
        assert record["input_tokens"] == 100
        assert record["output_tokens"] == 50
        assert record["cost"] == 0.001


def test_execution_history_filters_by_status(monkeypatch):
    with TestClient(app) as client:
        setup_application(client, monkeypatch)

        successful = execute_request(
            client,
            "success-001",
            "accounting-query",
        )

        failed = execute_request(
            client,
            "failed-001",
            "accounting-query",
        )

        assert successful.status_code == 200
        assert failed.status_code == 200

        response = client.get(
            "/applications/accounting-copilot/executions",
            params={"status": "failed"},
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["request_id"] == "failed-001"
        assert data["items"][0]["status"] == "failed"


def test_execution_history_supports_pagination(monkeypatch):
    with TestClient(app) as client:
        setup_application(client, monkeypatch)

        for index in range(3):
            response = execute_request(
                client,
                f"success-{index}",
                "accounting-query",
            )
            assert response.status_code == 200

        first_page = client.get(
            "/applications/accounting-copilot/executions",
            params={"limit": 2, "offset": 0},
        )

        second_page = client.get(
            "/applications/accounting-copilot/executions",
            params={"limit": 2, "offset": 2},
        )

        assert first_page.status_code == 200
        assert second_page.status_code == 200

        first_data = first_page.json()
        second_data = second_page.json()

        assert first_data["total"] == 3
        assert first_data["limit"] == 2
        assert first_data["offset"] == 0
        assert len(first_data["items"]) == 2

        assert second_data["total"] == 3
        assert second_data["offset"] == 2
        assert len(second_data["items"]) == 1

        first_ids = {
            item["execution_id"]
            for item in first_data["items"]
        }
        second_ids = {
            item["execution_id"]
            for item in second_data["items"]
        }

        assert first_ids.isdisjoint(second_ids)


def test_execution_history_is_isolated_by_application(monkeypatch):
    with TestClient(app) as client:
        setup_application(client, monkeypatch)

        register_application(client, "debugging-copilot")
        register_use_case(
            client,
            "debugging-copilot",
            "debugging-query",
        )

        execution = execute_request(
            client,
            "success-001",
            "accounting-query",
        )

        assert execution.status_code == 200

        accounting_history = client.get(
            "/applications/accounting-copilot/executions"
        )

        debugging_history = client.get(
            "/applications/debugging-copilot/executions"
        )

        assert accounting_history.status_code == 200
        assert debugging_history.status_code == 200

        assert accounting_history.json()["total"] == 1
        assert debugging_history.json()["total"] == 0


def test_execution_history_returns_404_for_unknown_application():
    with TestClient(app) as client:
        response = client.get(
            "/applications/missing-application/executions"
        )

        assert response.status_code == 404


def test_execution_history_rejects_invalid_pagination():
    with TestClient(app) as client:
        register_application(client, "accounting-copilot")

        response = client.get(
            "/applications/accounting-copilot/executions",
            params={"limit": 101},
        )

        assert response.status_code == 422


def test_execution_history_does_not_expose_raw_inputs_or_outputs(
    monkeypatch,
):
    with TestClient(app) as client:
        setup_application(client, monkeypatch)

        execution = execute_request(
            client,
            "success-001",
            "accounting-query",
        )

        assert execution.status_code == 200

        response = client.get(
            "/applications/accounting-copilot/executions"
        )

        assert response.status_code == 200

        record = response.json()["items"][0]

        assert "input" not in record
        assert "context" not in record
        assert "output" not in record
