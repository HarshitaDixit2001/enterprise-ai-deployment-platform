def test_record_release_decision_rejects_invalid_decision(
    tmp_path,
    monkeypatch,
):
    import pytest
    import app.services.audit_service as audit_service

    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    with pytest.raises(ValueError, match="Invalid release audit record"):
        audit_service.record_release_decision(
            decision={
                "candidate_id": "candidate-invalid",
                "decision": "permitted",
                "reasons": [],
                "checks": {},
                "evaluated_metrics": {},
            },
            use_case_id="customer-feedback",
        )

    assert not audit_path.exists()


def test_record_release_decision_persists_experiment_id(
    tmp_path,
    monkeypatch,
):
    import json
    import app.services.audit_service as audit_service

    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    record = audit_service.record_release_decision(
        decision={
            "candidate_id": "candidate-v1",
            "decision": "approved",
            "reasons": [],
            "checks": {"safety": True},
            "evaluated_metrics": {"safety_score": 0.99},
        },
        use_case_id="customer-feedback",
        experiment_id="experiment-123",
    )

    persisted = json.loads(audit_path.read_text(encoding="utf-8"))

    assert record["experiment_id"] == "experiment-123"
    assert persisted["experiment_id"] == "experiment-123"
    assert persisted["candidate_id"] == "candidate-v1"

def test_audit_history_skips_non_finite_metrics(
    tmp_path,
    monkeypatch,
):
    import json
    import app.services.audit_service as audit_service

    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    invalid_record = {
        "timestamp": "2026-10-11T10:00:00+00:00",
        "use_case_id": "customer-feedback",
        "candidate_id": "candidate-invalid",
        "decision": "approved",
        "reasons": [],
        "checks": {"safety": True},
        "evaluated_metrics": {"safety_score": float("nan")},
    }

    audit_path.write_text(
        json.dumps(invalid_record) + "\n",
        encoding="utf-8",
    )

    assert audit_service.list_release_decisions() == []

def test_audit_history_skips_non_object_records(
    tmp_path,
    monkeypatch,
):
    import json
    import app.services.audit_service as audit_service

    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    audit_path.write_text(
        json.dumps(["invalid", "record"]) + "\n",
        encoding="utf-8",
    )

    assert audit_service.list_release_decisions() == []


def test_audit_history_skips_records_with_missing_fields(
    tmp_path,
    monkeypatch,
):
    import json
    import app.services.audit_service as audit_service

    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    invalid_record = {
        "timestamp": "2026-10-11T10:00:00+00:00",
        "use_case_id": "customer-feedback",
        "candidate_id": "candidate-v1",
    }

    audit_path.write_text(
        json.dumps(invalid_record) + "\n",
        encoding="utf-8",
    )

    assert audit_service.list_release_decisions() == []


def test_audit_history_skips_invalid_decisions(
    tmp_path,
    monkeypatch,
):
    import json
    import app.services.audit_service as audit_service

    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    invalid_record = {
        "timestamp": "2026-10-11T10:00:00+00:00",
        "use_case_id": "customer-feedback",
        "candidate_id": "candidate-v1",
        "decision": "permitted",
        "reasons": [],
        "checks": {},
        "evaluated_metrics": {},
    }

    audit_path.write_text(
        json.dumps(invalid_record) + "\n",
        encoding="utf-8",
    )

    assert audit_service.list_release_decisions() == []