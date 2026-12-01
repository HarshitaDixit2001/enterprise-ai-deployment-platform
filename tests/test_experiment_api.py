from urllib import response

import pytest
from fastapi.testclient import TestClient

from app.evaluation.runner import Prediction
from app.main import app
from app.services import experiment_service
from app.services.audit_service import list_release_decisions


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register_use_case(client, use_case_id="experiment-api-test"):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "name": "Experiment API Test Use Case",
            "business_objective": (
                "Evaluate customer feedback classification."
            ),
            "risk_level": "medium",
            "evaluation_dataset": "customer_feedback_v1",
        },
    )

    assert response.status_code == 201


def experiment_payload(candidate_id="candidate-v1"):
    return {
        "candidate_id": candidate_id,
        "provider": {
            "provider_name": "test-provider",
            "base_url": "https://api.example.com/v1",
            "model_name": "test-model",
            "api_key": "test-secret-api-key",
            "input_usd_per_million": 1.0,
            "output_usd_per_million": 2.0,
        },
        "prompt": {
            "prompt_version": "v1",
            "template": (
                "Classify customer feedback into a category and priority. "
                "Return a JSON object."
            ),
        },
    }


def successful_prediction(case, config):
    return Prediction(
        case_id=case.case_id,
        predicted_category=case.expected_category,
        predicted_priority=case.expected_priority,
        latency_ms=25,
        cost_usd=0.001,
        safety_score=1.0,
        input_tokens=100,
        output_tokens=50,
    )


def test_create_experiment_api_returns_completed_experiment(
    client,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload(),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["use_case_id"] == "experiment-api-test"
    assert data["candidate_id"] == "candidate-v1"
    assert data["provider_name"] == "test-provider"
    assert data["model_name"] == "test-model"
    assert data["dataset_name"] == "customer_feedback_v1"
    assert data["status"] == "completed"

    assert data["metrics"] is not None
    assert data["metrics"]["task_success_rate"] == 1.0

    assert data["total_input_tokens"] > 0
    assert data["total_output_tokens"] > 0
    assert data["total_cost_usd"] > 0
    assert data["completed_at"] is not None


def test_create_experiment_api_never_returns_api_key(
    client,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload(),
    )

    assert response.status_code == 201
    assert "api_key" not in response.text
    assert "test-secret-api-key" not in response.text


def test_create_experiment_api_returns_404_for_missing_use_case(
    client,
):
    response = client.post(
        "/use-cases/missing-use-case/experiments",
        json=experiment_payload(),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"
    assert response.json()["error"]["message"] == "Use case not found."


def test_list_experiments_api_supports_filtering_and_pagination(
    client,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    first_response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload("candidate-v1"),
    )

    second_response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload("candidate-v2"),
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    response = client.get(
        "/experiments",
        params={
            "use_case_id": "experiment-api-test",
            "limit": 1,
            "offset": 0,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 2
    assert data["limit"] == 1
    assert data["offset"] == 0
    assert len(data["items"]) == 1


def test_get_experiment_api_returns_existing_experiment(
    client,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    create_response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload(),
    )

    assert create_response.status_code == 201

    experiment_id = create_response.json()["experiment_id"]

    response = client.get(
        f"/experiments/{experiment_id}"
    )

    assert response.status_code == 200
    assert response.json()["experiment_id"] == experiment_id
    assert response.json()["status"] == "completed"


def test_get_experiment_api_returns_404_for_missing_experiment(
    client,
):
    response = client.get(
        "/experiments/00000000-0000-0000-0000-000000000000"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"
    assert response.json()["error"]["message"] == "Experiment not found."


def test_create_experiment_api_validates_request(
    client,
):
    register_use_case(client)

    response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json={
            "candidate_id": "candidate-v1",
            "provider": {},
            "prompt": {},
        },
    )

    assert response.status_code == 422


def test_create_experiment_api_returns_sanitized_provider_failure(
    client,
    monkeypatch,
):
    register_use_case(client)

    def failing_prediction(case, config):
        raise RuntimeError(
            "Sensitive provider response and secret details"
        )

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        failing_prediction,
    )

    response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload(),
    )

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "HTTP_ERROR"
    assert response.json()["error"]["message"] == (
        "Experiment execution failed. Check experiment history."
    )

    assert "Sensitive provider response" not in response.text
    assert "test-secret-api-key" not in response.text


def test_experiment_release_decision_approves_completed_experiment(
    client,
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    create_response = client.post(
        "/use-cases/experiment-api-test/experiments",
        json=experiment_payload("release-candidate-v1"),
    )

    assert create_response.status_code == 201
    experiment_id = create_response.json()["experiment_id"]

    response = client.post(
        f"/evaluations/experiment-api-test/experiments/{experiment_id}/release-decision"
    )

    assert response.status_code == 200

    body = response.json()
    assert body["candidate_id"] == "release-candidate-v1"
    assert body["decision"] == "approved"
    assert all(body["checks"].values())

    history = client.get(
        "/evaluations/experiment-api-test/history"
    )

    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["candidate_id"] == "release-candidate-v1"

    audit_records = list_release_decisions(
        "experiment-api-test"
    )

    assert any(
        record.get("experiment_id") == experiment_id
        and record.get("candidate_id") == "release-candidate-v1"
        for record in audit_records
    )


def test_experiment_release_decision_returns_404_for_missing_experiment(
    client,
):
    register_use_case(client)

    response = client.post(
        "/evaluations/experiment-api-test/experiments/"
        "00000000-0000-0000-0000-000000000000/release-decision"
    )

    assert response.status_code == 404


def test_experiment_release_decision_rejects_unknown_use_case(
    client,
):
    response = client.post(
        "/evaluations/missing-use-case/experiments/"
        "00000000-0000-0000-0000-000000000000/release-decision"
    )

    assert response.status_code == 404
