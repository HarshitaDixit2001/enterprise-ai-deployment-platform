
from fastapi.testclient import TestClient

from app.evaluation.runner import Prediction
from app.main import app


client = TestClient(app)


def create_history_test_use_case(use_case_id: str) -> None:
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "name": "Deployment History Test",
            "business_objective": (
                "Test persistent deployment decision history."
            ),
            "risk_level": "medium",
            "evaluation_dataset": "customer_feedback_v1",
            "requires_human_approval": True,
        },
    )
    assert response.status_code == 201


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


def create_completed_experiment(
    use_case_id: str,
    candidate_id: str,
    monkeypatch,
) -> str:
    from app.services import experiment_service

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    response = client.post(
        f"/use-cases/{use_case_id}/experiments",
        json={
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
                    "Classify customer feedback into a category and "
                    "priority. Return a JSON object."
                ),
            },
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "completed"

    return response.json()["experiment_id"]


def create_deployment_decision(
    use_case_id: str,
    candidate_id: str,
    monkeypatch,
    human_approval_granted: bool = True,
) -> dict:
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json={
            "candidate_id": candidate_id,
            "experiment_id": experiment_id,
            "human_approval_granted": human_approval_granted,
        },
    )

    assert response.status_code == 200

    body = response.json()
    body["expected_experiment_id"] = experiment_id
    return body


def test_deployment_history_api_returns_persisted_decisions(monkeypatch):
    use_case_id = "deployment-history-api-basic"
    create_history_test_use_case(use_case_id)

    decision = create_deployment_decision(
        use_case_id,
        "candidate-v1",
        monkeypatch,
    )

    response = client.get(
        f"/deployments/{use_case_id}/history"
    )

    assert response.status_code == 200

    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1

    item = body["items"][0]

    assert item["use_case_id"] == use_case_id
    assert item["candidate_id"] == "candidate-v1"
    assert item["experiment_id"] == decision["expected_experiment_id"]
    assert item["decision"] in ["permitted", "blocked"]
    assert "deployment_id" in item
    assert "created_at" in item


def test_deployment_history_api_filters_and_paginates_with_true_total(
    monkeypatch,
):
    use_case_id = "deployment-history-api-pagination"
    create_history_test_use_case(use_case_id)

    create_deployment_decision(
        use_case_id,
        "candidate-a",
        monkeypatch,
    )
    create_deployment_decision(
        use_case_id,
        "candidate-b",
        monkeypatch,
    )
    create_deployment_decision(
        use_case_id,
        "candidate-a",
        monkeypatch,
    )

    response = client.get(
        f"/deployments/{use_case_id}/history",
        params={
            "candidate_id": "candidate-a",
            "limit": 1,
            "offset": 0,
        },
    )

    assert response.status_code == 200

    body = response.json()
    assert body["total"] == 2
    assert len(body["items"]) == 1
    assert body["items"][0]["candidate_id"] == "candidate-a"
    assert body["items"][0]["experiment_id"]
    assert body["limit"] == 1
    assert body["offset"] == 0


def test_deployment_history_api_returns_404_for_unknown_use_case():
    response = client.get(
        "/deployments/unknown-history-use-case/history"
    )

    assert response.status_code == 404


def test_deployment_history_api_rejects_invalid_limit():
    use_case_id = "deployment-history-invalid-limit"
    create_history_test_use_case(use_case_id)

    response = client.get(
        f"/deployments/{use_case_id}/history",
        params={"limit": 101},
    )

    assert response.status_code == 422


def test_deployment_history_api_rejects_negative_offset():
    use_case_id = "deployment-history-negative-offset"
    create_history_test_use_case(use_case_id)

    response = client.get(
        f"/deployments/{use_case_id}/history",
        params={"offset": -1},
    )

    assert response.status_code == 422
