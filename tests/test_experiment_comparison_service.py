
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.db.models import EvaluationExperiment
from app.evaluation.runner import Prediction
from app.main import app
from app.models.experiment import ExperimentCreateRequest
from app.models.experiment_comparison import ExperimentComparisonRequest
from app.services import experiment_service
from app.services.experiment_comparison_service import (
    ExperimentComparisonNotFoundError,
    ExperimentComparisonValidationError,
    compare_persisted_experiments,
)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register_use_case(client, use_case_id="comparison-test"):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "name": "Comparison Test Use Case",
            "business_objective": "Compare persisted AI evaluation experiments.",
            "risk_level": "medium",
            "evaluation_dataset": "customer_feedback_v1",
        },
    )

    assert response.status_code == 201


def experiment_request(candidate_id):
    return ExperimentCreateRequest(
        candidate_id=candidate_id,
        provider={
            "provider_name": "test-provider",
            "base_url": "https://api.example.com/v1",
            "model_name": "test-model",
            "api_key": "test-secret-api-key",
            "input_usd_per_million": 1.0,
            "output_usd_per_million": 2.0,
        },
        prompt={
            "prompt_version": "v1",
            "template": (
                "Classify customer feedback into a category and priority. "
                "Return a JSON object."
            ),
        },
    )


def run_async(coroutine):
    return asyncio.run(coroutine)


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


def test_compare_persisted_experiments(
    client,
    test_session_factory,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    async def execute():
        async with test_session_factory() as session:
            experiment_a = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v1"),
            )

            experiment_b = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v2"),
            )

            comparison = await compare_persisted_experiments(
                session,
                ExperimentComparisonRequest(
                    experiment_a_id=experiment_a.experiment_id,
                    experiment_b_id=experiment_b.experiment_id,
                ),
            )

            return experiment_a, experiment_b, comparison

    experiment_a, experiment_b, comparison = run_async(execute())

    assert comparison.use_case_id == "comparison-test"
    assert comparison.dataset_name == "customer_feedback_v1"

    assert comparison.candidate_a.experiment_id == experiment_a.experiment_id
    assert comparison.candidate_b.experiment_id == experiment_b.experiment_id

    assert comparison.candidate_a.candidate_id == "candidate-v1"
    assert comparison.candidate_b.candidate_id == "candidate-v2"

    assert comparison.candidate_a.metrics.task_success_rate == 1.0
    assert comparison.candidate_b.metrics.task_success_rate == 1.0

    assert comparison.candidate_a.total_input_tokens > 0
    assert comparison.candidate_b.total_output_tokens > 0

    assert comparison.differences_b_minus_a == {
        "task_success_rate": 0.0,
        "category_accuracy": 0.0,
        "priority_accuracy": 0.0,
        "average_latency_ms": 0.0,
        "average_cost_usd": 0.0,
    }

    assert all(
        value == "unchanged"
        for value in comparison.interpretation.values()
    )

    assert comparison.generated_at is not None
    assert comparison.limitations


def test_comparison_rejects_same_experiment_id():
    request = ExperimentComparisonRequest(
        experiment_a_id="same-experiment",
        experiment_b_id="same-experiment",
    )

    async def execute():
        from unittest.mock import AsyncMock

        session = AsyncMock()

        with pytest.raises(ExperimentComparisonValidationError):
            await compare_persisted_experiments(session, request)

        session.get.assert_not_called()

    run_async(execute())


def test_comparison_rejects_missing_experiment(
    test_session_factory,
):
    request = ExperimentComparisonRequest(
        experiment_a_id="missing-experiment-a",
        experiment_b_id="missing-experiment-b",
    )

    async def execute():
        async with test_session_factory() as session:
            with pytest.raises(ExperimentComparisonNotFoundError):
                await compare_persisted_experiments(session, request)

    run_async(execute())


def test_comparison_rejects_failed_experiment(
    client,
    test_session_factory,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    async def execute():
        async with test_session_factory() as session:
            experiment_a = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v1"),
            )

            experiment_b = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v2"),
            )

            record = await session.get(
                EvaluationExperiment,
                experiment_b.experiment_id,
            )
            record.status = "failed"
            await session.commit()

            with pytest.raises(ExperimentComparisonValidationError):
                await compare_persisted_experiments(
                    session,
                    ExperimentComparisonRequest(
                        experiment_a_id=experiment_a.experiment_id,
                        experiment_b_id=experiment_b.experiment_id,
                    ),
                )

    run_async(execute())


def test_comparison_rejects_different_datasets(
    client,
    test_session_factory,
    monkeypatch,
):
    register_use_case(client)

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    async def execute():
        async with test_session_factory() as session:
            experiment_a = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v1"),
            )

            experiment_b = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v2"),
            )

            record = await session.get(
                EvaluationExperiment,
                experiment_b.experiment_id,
            )
            record.dataset_name = "different_dataset"
            await session.commit()

            with pytest.raises(
                ExperimentComparisonValidationError,
                match="same evaluation dataset",
            ):
                await compare_persisted_experiments(
                    session,
                    ExperimentComparisonRequest(
                        experiment_a_id=experiment_a.experiment_id,
                        experiment_b_id=experiment_b.experiment_id,
                    ),
                )

    run_async(execute())


def test_comparison_rejects_different_use_cases(
    client,
    test_session_factory,
    monkeypatch,
):
    register_use_case(client, "comparison-test")
    register_use_case(client, "comparison-test-other")

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        successful_prediction,
    )

    async def execute():
        async with test_session_factory() as session:
            experiment_a = await experiment_service.create_experiment(
                session,
                "comparison-test",
                experiment_request("candidate-v1"),
            )

            experiment_b = await experiment_service.create_experiment(
                session,
                "comparison-test-other",
                experiment_request("candidate-v2"),
            )

            with pytest.raises(
                ExperimentComparisonValidationError,
                match="same use case",
            ):
                await compare_persisted_experiments(
                    session,
                    ExperimentComparisonRequest(
                        experiment_a_id=experiment_a.experiment_id,
                        experiment_b_id=experiment_b.experiment_id,
                    ),
                )

    run_async(execute())
