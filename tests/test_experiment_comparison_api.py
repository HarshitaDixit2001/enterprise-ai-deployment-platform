
import pytest
from fastapi.testclient import TestClient

from app.db.models import EvaluationExperiment
from app.evaluation.runner import Prediction
from app.main import app
from app.services import experiment_service


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register_use_case(client, use_case_id="comparison-api-test"):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "name": "Comparison API Test Use Case",
            "business_objective": "Compare persisted AI experiments.",
            "risk_level": "medium",
            "evaluation_dataset": "customer_feedback_v1",
        },
    )

    assert response.status_code == 201


def experiment_payload(candidate_id):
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


def create_two_experiments(client, monkeypatch):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    response_a = client.post(
        "/use-cases/comparison-api-test/experiments",
        json=experiment_payload("candidate-v1"),
    )

    response_b = client.post(
        "/use-cases/comparison-api-test/experiments",
        json=experiment_payload("candidate-v2"),
    )

    assert response_a.status_code == 201
    assert response_b.status_code == 201

    return (
        response_a.json()["experiment_id"],
        response_b.json()["experiment_id"],
    )


def test_compare_experiments_api_returns_comparison(
    client,
    monkeypatch,
):
    experiment_a_id, experiment_b_id = create_two_experiments(
        client,
        monkeypatch,
    )

    response = client.post(
        "/experiments/compare",
        json={
            "experiment_a_id": experiment_a_id,
            "experiment_b_id": experiment_b_id,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["use_case_id"] == "comparison-api-test"
    assert data["dataset_name"] == "customer_feedback_v1"

    assert data["candidate_a"]["experiment_id"] == experiment_a_id
    assert data["candidate_b"]["experiment_id"] == experiment_b_id

    assert data["candidate_a"]["candidate_id"] == "candidate-v1"
    assert data["candidate_b"]["candidate_id"] == "candidate-v2"

    assert data["differences_b_minus_a"]["task_success_rate"] == 0.0
    assert data["interpretation"]["task_success_rate"] == "unchanged"

    assert data["generated_at"] is not None
    assert data["limitations"]


def test_compare_experiments_api_returns_404_for_missing_experiment(
    client,
):
    response = client.post(
        "/experiments/compare",
        json={
            "experiment_a_id": "missing-experiment-a",
            "experiment_b_id": "missing-experiment-b",
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_compare_experiments_api_rejects_same_experiment_id(
    client,
):
    response = client.post(
        "/experiments/compare",
        json={
            "experiment_a_id": "same-experiment",
            "experiment_b_id": "same-experiment",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_compare_experiments_api_rejects_failed_experiment(
    client,
    test_session_factory,
    monkeypatch,
):
    experiment_a_id, experiment_b_id = create_two_experiments(
        client,
        monkeypatch,
    )

    async def mark_failed():
        async with test_session_factory() as session:
            record = await session.get(
                EvaluationExperiment,
                experiment_b_id,
            )
            record.status = "failed"
            await session.commit()

    import asyncio

    asyncio.run(mark_failed())

    response = client.post(
        "/experiments/compare",
        json={
            "experiment_a_id": experiment_a_id,
            "experiment_b_id": experiment_b_id,
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_compare_experiments_api_validates_request(client):
    response = client.post(
        "/experiments/compare",
        json={
            "experiment_a_id": "experiment-a",
        },
    )

    assert response.status_code == 422
