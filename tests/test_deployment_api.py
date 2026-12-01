
from fastapi.testclient import TestClient

from app.evaluation.runner import Prediction
from app.main import app
from app.services.audit_service import record_release_decision


client = TestClient(app)


def create_deployment_test_use_case(use_case_id: str) -> None:
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "name": "Customer Feedback Classification",
            "business_objective": (
                "Classify customer feedback and route urgent complaints "
                "to the appropriate business team."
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


def record_release(
    use_case_id: str,
    candidate_id: str,
    experiment_id: str,
    decision: str,
) -> None:
    record_release_decision(
        use_case_id=use_case_id,
        experiment_id=experiment_id,
        decision={
            "candidate_id": candidate_id,
            "decision": decision,
            "reasons": [],
            "checks": {},
            "evaluated_metrics": {},
        },
    )


def deployment_request(candidate_id, experiment_id, approval=True):
    return {
        "candidate_id": candidate_id,
        "experiment_id": experiment_id,
        "human_approval_granted": approval,
    }


def test_deployment_policy_api_permits_approved_experiment(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-approved"
    candidate_id = "candidate-v1"

    create_deployment_test_use_case(use_case_id)
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )
    record_release(
        use_case_id,
        candidate_id,
        experiment_id,
        "approved",
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, experiment_id),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "permitted"


def test_deployment_policy_api_blocks_missing_human_approval(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-no-approval"
    candidate_id = "candidate-v2"

    create_deployment_test_use_case(use_case_id)
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )
    record_release(
        use_case_id,
        candidate_id,
        experiment_id,
        "approved",
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(
            candidate_id,
            experiment_id,
            approval=False,
        ),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "blocked"
    assert response.json()["checks"]["human_approval"] is False


def test_deployment_policy_api_blocks_without_release_record(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-no-release"
    candidate_id = "candidate-without-release"

    create_deployment_test_use_case(use_case_id)
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, experiment_id),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "blocked"
    assert body["checks"]["release_gate_approved"] is False


def test_deployment_policy_api_blocks_rejected_release(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-rejected"
    candidate_id = "candidate-v3"

    create_deployment_test_use_case(use_case_id)
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )
    record_release(
        use_case_id,
        candidate_id,
        experiment_id,
        "rejected",
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, experiment_id),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "blocked"


def test_deployment_policy_api_returns_404_for_unknown_use_case():
    response = client.post(
        "/deployments/unknown-deployment-case/policy-check",
        json=deployment_request(
            "candidate-v1",
            "00000000-0000-0000-0000-000000000000",
        ),
    )

    assert response.status_code == 404


def test_deployment_policy_api_rejects_invalid_request():
    response = client.post(
        "/deployments/deployment-api-invalid/policy-check",
        json={
            "candidate_id": "",
            "human_approval_granted": True,
        },
    )

    assert response.status_code == 422


def test_deployment_policy_api_returns_404_for_unknown_experiment():
    use_case_id = "deployment-api-unknown-experiment"
    create_deployment_test_use_case(use_case_id)

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(
            "candidate-v1",
            "00000000-0000-0000-0000-000000000000",
        ),
    )

    assert response.status_code == 404


def test_deployment_policy_api_rejects_experiment_from_another_use_case(
    monkeypatch,
):
    first_use_case = "deployment-api-experiment-owner"
    second_use_case = "deployment-api-wrong-owner"

    create_deployment_test_use_case(first_use_case)
    create_deployment_test_use_case(second_use_case)

    experiment_id = create_completed_experiment(
        first_use_case,
        "candidate-v1",
        monkeypatch,
    )

    response = client.post(
        f"/deployments/{second_use_case}/policy-check",
        json=deployment_request("candidate-v1", experiment_id),
    )

    assert response.status_code == 422
    assert "does not belong" in response.json()["error"]["message"]


def test_deployment_policy_api_rejects_candidate_mismatch(
    monkeypatch,
):
    use_case_id = "deployment-api-candidate-mismatch"
    create_deployment_test_use_case(use_case_id)

    experiment_id = create_completed_experiment(
        use_case_id,
        "candidate-original",
        monkeypatch,
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request("candidate-different", experiment_id),
    )

    assert response.status_code == 422
    assert "does not match" in response.json()["error"]["message"]


def test_legacy_release_without_experiment_id_cannot_authorize_deployment(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-legacy-release"
    candidate_id = "candidate-legacy"

    create_deployment_test_use_case(use_case_id)
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )

    # Historical record: no experiment_id.
    record_release_decision(
        use_case_id=use_case_id,
        decision={
            "candidate_id": candidate_id,
            "decision": "approved",
            "reasons": [],
            "checks": {},
            "evaluated_metrics": {},
        },
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, experiment_id),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "blocked"
    assert response.json()["checks"]["release_gate_approved"] is False


def test_release_for_another_experiment_cannot_authorize_deployment(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-cross-experiment"
    candidate_id = "candidate-shared"

    create_deployment_test_use_case(use_case_id)

    approved_experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )
    other_experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )

    assert approved_experiment_id != other_experiment_id

    record_release(
        use_case_id,
        candidate_id,
        approved_experiment_id,
        "approved",
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, other_experiment_id),
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "blocked"
    assert response.json()["checks"]["release_gate_approved"] is False


def test_deployment_policy_api_uses_latest_decision_for_same_experiment(
    monkeypatch,
    tmp_path,
):
    import app.services.audit_service as audit_service

    monkeypatch.setattr(
        audit_service,
        "AUDIT_LOG_PATH",
        tmp_path / "release_audit.jsonl",
    )

    use_case_id = "deployment-api-latest-decision"
    candidate_id = "candidate-latest"

    create_deployment_test_use_case(use_case_id)
    experiment_id = create_completed_experiment(
        use_case_id,
        candidate_id,
        monkeypatch,
    )

    record_release(
        use_case_id,
        candidate_id,
        experiment_id,
        "approved",
    )
    record_release(
        use_case_id,
        candidate_id,
        experiment_id,
        "rejected",
    )

    response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, experiment_id),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "blocked"
    assert body["checks"]["release_gate_approved"] is False


def test_deployment_policy_api_rejects_failed_experiment(
    monkeypatch,
):
    from app.services import experiment_service

    def failed_prediction(case, config):
        raise RuntimeError("Simulated provider execution failure.")

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        failed_prediction,
    )

    use_case_id = "deployment-api-failed-experiment"
    candidate_id = "candidate-failed"

    create_deployment_test_use_case(use_case_id)

    # Experiment execution fails, but its record should remain persisted.
    creation_response = client.post(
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

    assert creation_response.status_code == 502

    # Retrieve the persisted failed experiment.
    history_response = client.get(
        "/experiments",
        params={"use_case_id": use_case_id},
    )

    assert history_response.status_code == 200

    experiments = history_response.json()["items"]
    assert len(experiments) == 1

    failed_experiment = experiments[0]
    experiment_id = failed_experiment["experiment_id"]

    assert failed_experiment["candidate_id"] == candidate_id
    assert failed_experiment["status"] == "failed"
    assert failed_experiment["error_code"] == (
        "EXPERIMENT_EXECUTION_FAILED"
    )

    # A failed experiment must not reach deployment authorization.
    deployment_response = client.post(
        f"/deployments/{use_case_id}/policy-check",
        json=deployment_request(candidate_id, experiment_id),
    )

    assert deployment_response.status_code == 409
    assert "Only completed experiments" in (
        deployment_response.json()["error"]["message"]
    )

    # Rejected requests must not create deployment history records.
    deployment_history = client.get(
        f"/deployments/{use_case_id}/history",
    )

    assert deployment_history.status_code == 200
    assert deployment_history.json()["total"] == 0
