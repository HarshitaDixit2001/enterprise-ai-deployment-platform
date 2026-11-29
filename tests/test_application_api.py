
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def valid_payload() -> dict:
    return {
        "application_id": "accounting-copilot",
        "name": "AI Accounting Copilot",
        "description": "AI-powered accounting assistance.",
        "application_version": "1.0.0",
        "contract_version": "1.0",
        "integration_type": "rest_api",
        "capabilities": [
            "rag",
            "accounting_qa",
            "transaction_explanation",
        ],
        "status": "registered",
        "metadata": {
            "environment": "development",
        },
    }


def test_register_application(client):
    response = client.post(
        "/applications",
        json=valid_payload(),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["application_id"] == "accounting-copilot"
    assert data["name"] == "AI Accounting Copilot"
    assert data["integration_type"] == "rest_api"
    assert data["status"] == "registered"
    assert data["metadata"]["environment"] == "development"


def test_duplicate_application_is_rejected(client):
    payload = valid_payload()

    first = client.post("/applications", json=payload)
    second = client.post("/applications", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_get_application(client):
    client.post(
        "/applications",
        json=valid_payload(),
    )

    response = client.get(
        "/applications/accounting-copilot"
    )

    assert response.status_code == 200
    assert response.json()["application_id"] == "accounting-copilot"


def test_get_missing_application_returns_404(client):
    response = client.get(
        "/applications/does-not-exist"
    )

    assert response.status_code == 404


def test_list_applications(client):
    client.post(
        "/applications",
        json=valid_payload(),
    )

    response = client.get("/applications")

    assert response.status_code == 200
    assert any(
        item["application_id"] == "accounting-copilot"
        for item in response.json()
    )


def test_update_application(client):
    client.post(
        "/applications",
        json=valid_payload(),
    )

    response = client.patch(
        "/applications/accounting-copilot",
        json={
            "name": "Updated AI Accounting Copilot",
            "status": "active",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["name"] == "Updated AI Accounting Copilot"
    assert data["status"] == "active"
    assert data["contract_version"] == "1.0"


def test_update_missing_application_returns_404(client):
    response = client.patch(
        "/applications/does-not-exist",
        json={"status": "active"},
    )

    assert response.status_code == 404


def test_invalid_application_is_rejected(client):
    payload = valid_payload()
    payload["application_id"] = "ab"

    response = client.post(
        "/applications",
        json=payload,
    )

    assert response.status_code == 422



def test_application_use_cases_returns_associated_use_cases(client):
    client.post(
        "/applications",
        json=valid_payload(),
    )

    use_case_payload = {
        "use_case_id": "accounting-qa",
        "application_id": "accounting-copilot",
        "name": "Accounting Question Answering",
        "business_objective": (
            "Answer accounting questions using verified knowledge."
        ),
        "risk_level": "medium",
        "evaluation_dataset": "customer_feedback_v1",
        "requires_human_approval": True,
    }

    create_response = client.post(
        "/use-cases",
        json=use_case_payload,
    )

    assert create_response.status_code == 201

    response = client.get(
        "/applications/accounting-copilot/use-cases"
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["use_case_id"] == "accounting-qa"
    assert data[0]["application_id"] == "accounting-copilot"


def test_application_without_use_cases_returns_empty_list(client):
    client.post(
        "/applications",
        json=valid_payload(),
    )

    response = client.get(
        "/applications/accounting-copilot/use-cases"
    )

    assert response.status_code == 200
    assert response.json() == []


def test_application_use_cases_returns_404_for_missing_application(client):
    response = client.get(
        "/applications/does-not-exist/use-cases"
    )

    assert response.status_code == 404


def test_register_application_rejects_secret_metadata(client):
    payload = valid_payload()
    payload["metadata"] = {
        "environment": "development",
        "provider": {
            "api_key": "test-secret",
        },
    }

    response = client.post("/applications", json=payload)

    assert response.status_code == 422


def test_update_application_rejects_secret_metadata(client):
    client.post("/applications", json=valid_payload())

    response = client.patch(
        "/applications/accounting-copilot",
        json={
            "metadata": {
                "environment": "production",
                "nested": {
                    "client_secret": "test-secret",
                },
            },
        },
    )

    assert response.status_code == 422


def test_register_application_normalizes_capabilities(client):
    payload = valid_payload()
    payload["capabilities"] = [" RAG ", "Accounting_QA"]

    response = client.post("/applications", json=payload)

    assert response.status_code == 201
    assert response.json()["capabilities"] == [
        "rag",
        "accounting_qa",
    ]


def test_register_application_rejects_duplicate_capabilities(client):
    payload = valid_payload()
    payload["capabilities"] = ["rag", "RAG"]

    response = client.post("/applications", json=payload)

    assert response.status_code == 422


def test_register_application_rejects_invalid_capability(client):
    payload = valid_payload()
    payload["capabilities"] = ["rag-search"]

    response = client.post("/applications", json=payload)

    assert response.status_code == 422


def test_update_application_rejects_duplicate_capabilities(client):
    client.post("/applications", json=valid_payload())

    response = client.patch(
        "/applications/accounting-copilot",
        json={"capabilities": ["rag", "RAG"]},
    )

    assert response.status_code == 422