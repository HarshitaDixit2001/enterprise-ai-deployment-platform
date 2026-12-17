import asyncio

import pytest
from fastapi.testclient import TestClient

from app.db.models import EvaluationExperiment
from app.evaluation.runner import Prediction
from app.main import app
from app.models.experiment import ExperimentCreateRequest
from app.services import experiment_service
from app.services.experiment_service import (
    ExperimentExecutionError,
    create_experiment,
    get_experiment,
    list_experiments,
)
from app.services.use_case_registry import UseCaseNotFoundError
from app.evaluation.provider_predictor import (
    ProviderRequestError,
    ProviderResponseError,
)

@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register_use_case(client, use_case_id="experiment-test"):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": use_case_id,
            "name": "Experiment Test Use Case",
            "business_objective": "Evaluate customer feedback classification.",
            "risk_level": "medium",
            "evaluation_dataset": "customer_feedback_v1",
        },
    )

    assert response.status_code == 201


def experiment_request():
    return ExperimentCreateRequest(
        candidate_id="candidate-v1",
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


def test_create_experiment_persists_successful_results(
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
            return await create_experiment(
                session,
                "experiment-test",
                experiment_request(),
            )

    response = run_async(execute())

    assert response.status == "completed"
    assert response.candidate_id == "candidate-v1"
    assert response.provider_name == "test-provider"
    assert response.model_name == "test-model"
    assert response.dataset_name == "customer_feedback_v1"

    assert response.metrics is not None
    assert response.metrics.task_success_rate == 1.0
    assert response.metrics.category_accuracy == 1.0
    assert response.metrics.priority_accuracy == 1.0

    assert response.total_input_tokens == (
        response.metrics.total_cases * 100
    )
    assert response.total_output_tokens == (
        response.metrics.total_cases * 50
    )
    assert response.total_cost_usd == pytest.approx(
        response.metrics.total_cases * 0.001
    )

    assert response.completed_at is not None
    assert response.error_code is None
    assert response.total_cases == response.metrics.total_cases
    assert response.completed_cases == response.metrics.total_cases

def test_experiment_does_not_persist_or_return_api_key(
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
            response = await create_experiment(
                session,
                "experiment-test",
                experiment_request(),
            )

            record = await session.get(
                EvaluationExperiment,
                response.experiment_id,
            )

            return response, record

    response, record = run_async(execute())

    assert record is not None
    assert "api_key" not in record.provider_config
    assert "test-secret-api-key" not in str(record.provider_config)

    response_data = response.model_dump()
    assert "provider" not in response_data
    assert "api_key" not in response_data
    assert "test-secret-api-key" not in str(response_data)



@pytest.mark.parametrize(
    ("failure", "expected_error_code"),
    [
        (
            RuntimeError("Sensitive provider response and secret details"),
            "EXPERIMENT_EXECUTION_FAILED",
        ),
        (
            ProviderRequestError("Sensitive provider request details"),
            "PROVIDER_REQUEST_FAILED",
        ),
        (
            ProviderResponseError("Sensitive provider response details"),
            "PROVIDER_RESPONSE_INVALID",
        ),
    ],
)
def test_experiment_failure_is_persisted_with_sanitized_error(
    client,
    test_session_factory,
    monkeypatch,
    failure,
    expected_error_code,
):
    register_use_case(client)

    def failing_prediction(case, config):
        raise failure

    monkeypatch.setattr(
        experiment_service,
        "predict_with_provider",
        failing_prediction,
    )

    async def execute():
        async with test_session_factory() as session:
            with pytest.raises(ExperimentExecutionError):
                await create_experiment(
                    session,
                    "experiment-test",
                    experiment_request(),
                )

            result = await session.execute(
                select_experiment_statement()
            )
            return result.scalars().first()

    record = run_async(execute())

    assert record is not None
    assert record.status == "failed"
    assert record.error_code == expected_error_code
    assert record.completed_at is not None
    assert "Sensitive provider" not in str(record.error_code)



def test_create_experiment_rejects_missing_use_case(
    test_session_factory,
):
    async def execute():
        async with test_session_factory() as session:
            with pytest.raises(UseCaseNotFoundError):
                await create_experiment(
                    session,
                    "missing-use-case",
                    experiment_request(),
                )

    run_async(execute())


def select_experiment_statement():
    from sqlalchemy import select

    return select(EvaluationExperiment)



def test_get_and_list_experiments(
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
            created = await create_experiment(
                session,
                "experiment-test",
                experiment_request(),
            )

            retrieved = await get_experiment(
                session,
                created.experiment_id,
            )

            second_created = await create_experiment(
                session,
                "experiment-test",
                ExperimentCreateRequest(
                    candidate_id="candidate-v2",
                    provider=experiment_request().provider,
                    prompt=experiment_request().prompt,
                ),
            )

            listed = await list_experiments(
                session,
                use_case_id="experiment-test",
                limit=10,
                offset=0,
            )

            all_experiments = await list_experiments(
                session,
                limit=10,
                offset=0,
            )

            paginated = await list_experiments(
                session,
                use_case_id="experiment-test",
                limit=1,
                offset=1,
            )

            return (
                created,
                second_created,
                retrieved,
                listed,
                all_experiments,
                paginated,
            )

    (
        created,
        second_created,
        retrieved,
        listed,
        all_experiments,
        paginated,
    ) = run_async(execute())

    assert retrieved.experiment_id == created.experiment_id

    assert listed.total == 2
    assert len(listed.items) == 2

    assert all_experiments.total == 2
    assert len(all_experiments.items) == 2

    assert paginated.total == 2
    assert len(paginated.items) == 1
    assert paginated.offset == 1
    assert paginated.limit == 1
    assert (
        paginated.items[0].experiment_id
        == listed.items[1].experiment_id
    )
