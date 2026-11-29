
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)


def test_execution_request_accepts_valid_payload():
    request = ApplicationExecutionRequest(
        request_id="req-001",
        use_case_id="accounting-qa",
        input={"question": "Explain this transaction."},
    )

    assert request.request_id == "req-001"
    assert request.use_case_id == "accounting-qa"
    assert request.context == {}


def test_execution_request_rejects_missing_request_id():
    with pytest.raises(ValidationError):
        ApplicationExecutionRequest(
            use_case_id="accounting-qa",
            input={"question": "Explain this transaction."},
        )


def test_successful_execution_response():
    response = ApplicationExecutionResponse(
        request_id="req-001",
        status="succeeded",
        output={"answer": "Transaction explanation."},
        latency_ms=125.5,
        input_tokens=100,
        output_tokens=50,
        cost=0.002,
    )

    assert response.status == "succeeded"
    assert response.output["answer"] == "Transaction explanation."
    assert response.input_tokens == 100


def test_failed_execution_response():
    response = ApplicationExecutionResponse(
        request_id="req-002",
        status="failed",
        error_code="APPLICATION_ERROR",
        error_message="Execution failed.",
        latency_ms=80,
    )

    assert response.status == "failed"
    assert response.output is None
    assert response.error_code == "APPLICATION_ERROR"


def test_successful_execution_requires_output():
    with pytest.raises(ValidationError):
        ApplicationExecutionResponse(
            request_id="req-003",
            status="succeeded",
            latency_ms=100,
        )


def test_failed_execution_rejects_output():
    with pytest.raises(ValidationError):
        ApplicationExecutionResponse(
            request_id="req-004",
            status="failed",
            output={"answer": "Unexpected output."},
            latency_ms=100,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("latency_ms", -1),
        ("input_tokens", -1),
        ("output_tokens", -1),
        ("cost", -0.01),
    ],
)
def test_execution_response_rejects_negative_metrics(field, value):
    payload = {
        "request_id": "req-005",
        "status": "succeeded",
        "output": {"answer": "Valid output."},
        "latency_ms": 100,
    }
    payload[field] = value

    with pytest.raises(ValidationError):
        ApplicationExecutionResponse(**payload)


def test_health_response_accepts_valid_status():
    response = ApplicationHealthResponse(
        status="healthy",
        application_version="1.0.0",
        checked_at=datetime.now(timezone.utc),
        details={"component": "api"},
    )

    assert response.status == "healthy"
    assert response.application_version == "1.0.0"
    assert response.details["component"] == "api"


def test_health_response_rejects_invalid_status():
    with pytest.raises(ValidationError):
        ApplicationHealthResponse(
            status="unknown",
            checked_at=datetime.now(timezone.utc),
        )
