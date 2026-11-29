
from fastapi.testclient import TestClient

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


def create_deployment_decision(
    use_case_id: str,
    candidate_id: str,
    human_approval_granted: bool = True,
) -> dict:
    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json={
            "candidate_id": candidate_id,
            "human_approval_granted": human_approval_granted,
        },
    )
    assert response.status_code == 200
    return response.json()


def test_deployment_history_api_returns_persisted_decisions():
    use_case_id = "deployment-history-api-basic"
    create_history_test_use_case(use_case_id)

    create_deployment_decision(use_case_id, "candidate-v1")

    response = client.get(
        f"/deployments/{use_case_id}/history"
    )

    assert response.status_code == 200

    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["use_case_id"] == use_case_id
    assert body["items"][0]["candidate_id"] == "candidate-v1"
    assert body["items"][0]["decision"] in ["permitted", "blocked"]
    assert "deployment_id" in body["items"][0]
    assert "created_at" in body["items"][0]


def test_deployment_history_api_filters_and_paginates_with_true_total():
    use_case_id = "deployment-history-api-pagination"
    create_history_test_use_case(use_case_id)

    create_deployment_decision(use_case_id, "candidate-a")
    create_deployment_decision(use_case_id, "candidate-b")
    create_deployment_decision(use_case_id, "candidate-a")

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
