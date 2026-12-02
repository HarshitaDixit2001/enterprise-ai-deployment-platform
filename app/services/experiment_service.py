
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EvaluationExperiment, UseCaseRecord
from app.evaluation.dataset import load_named_dataset
from app.evaluation.experiment_config import ExperimentConfig
from app.evaluation.provider_predictor import ProviderRequestError, predict_with_provider
from app.evaluation.runner import evaluate_predictions
from app.models.experiment import (
    ExperimentCreateRequest,
    ExperimentListResponse,
    ExperimentResponse,
)
from app.evaluation.provider_predictor import (
    ProviderRequestError,
    ProviderResponseError,
    predict_with_provider,
)
from app.services.use_case_registry import UseCaseNotFoundError
from app.evaluation.provider_predictor import ProviderRequestError, predict_with_provider
from app.evaluation.provider_predictor import (
    ProviderRequestError,
    ProviderResponseError,
    predict_with_provider,
)
from app.evaluation.provider_predictor import (
    ProviderRequestError,
    ProviderResponseError,
    predict_with_provider,
)

class ExperimentExecutionError(Exception):
    """Raised when an experiment cannot be executed."""

class ExperimentNotFoundError(Exception):
    """Raised when an experiment cannot be found."""

def _record_to_response(
    record: EvaluationExperiment,
) -> ExperimentResponse:
    return ExperimentResponse(
        experiment_id=record.experiment_id,
        use_case_id=record.use_case_id,
        candidate_id=record.candidate_id,
        provider_name=record.provider_name,
        provider_base_url=record.provider_base_url,
        model_name=record.model_name,
        prompt_version=record.prompt_version,
        prompt_hash=record.prompt_hash,
        prompt_template=record.prompt_template,
        dataset_name=record.dataset_name,
        status=record.status,
        total_cases=record.total_cases,
        completed_cases=record.completed_cases,
        metrics=record.metrics,
        total_input_tokens=record.total_input_tokens,
        total_output_tokens=record.total_output_tokens,
        total_cost_usd=record.total_cost_usd,
        error_code=record.error_code,
        created_at=record.created_at,
        completed_at=record.completed_at,
    )


async def create_experiment(
    session: AsyncSession,
    use_case_id: str,
    request: ExperimentCreateRequest,
) -> ExperimentResponse:
    """Create, execute, and persist a provider evaluation experiment."""

    use_case = await session.get(UseCaseRecord, use_case_id)

    if use_case is None:
        raise UseCaseNotFoundError(
            f"Use case '{use_case_id}' was not found."
        )

    if request.provider.api_key == "":
        raise ValueError("Provider API key must not be empty.")

    experiment_config = ExperimentConfig(
        candidate_id=request.candidate_id,
        provider=request.provider,
        prompt=request.prompt,
        dataset_name=use_case.evaluation_dataset,
    )

    record = EvaluationExperiment(
        experiment_id=str(uuid4()),
        use_case_id=use_case_id,
        candidate_id=experiment_config.candidate_id,
        provider_name=experiment_config.provider.provider_name,
        provider_base_url=experiment_config.provider.base_url,
        model_name=experiment_config.provider.model_name,
        prompt_version=experiment_config.prompt.prompt_version,
        prompt_template=experiment_config.prompt.template,
        prompt_hash=experiment_config.prompt.sha256,
        dataset_name=experiment_config.dataset_name,
        provider_config={
            "provider_name": experiment_config.provider.provider_name,
            "base_url": experiment_config.provider.base_url,
            "model_name": experiment_config.provider.model_name,
            "input_usd_per_million": (
                experiment_config.provider.input_usd_per_million
            ),
            "output_usd_per_million": (
                experiment_config.provider.output_usd_per_million
            ),
        },
        status="running",
    )

    session.add(record)

    try:
        await session.commit()
        await session.refresh(record)

    except Exception:
        await session.rollback()
        raise

    try:
        cases = load_named_dataset(experiment_config.dataset_name)

        record.total_cases = len(cases)
        record.completed_cases = 0
        await session.commit()

        predictions = []

        for case in cases:
            prediction = await asyncio.to_thread(
                predict_with_provider,
                case,
                experiment_config,
            )
            predictions.append(prediction)

            record.completed_cases += 1
            await session.commit()

        report = evaluate_predictions(cases, predictions)

        input_token_values = [
            prediction.input_tokens
            for prediction in predictions
        ]
        output_token_values = [
            prediction.output_tokens
            for prediction in predictions
        ]

        total_input_tokens = (
            sum(input_token_values)
            if all(value is not None for value in input_token_values)
            else None
        )
        total_output_tokens = (
            sum(output_token_values)
            if all(value is not None for value in output_token_values)
            else None
        )

        record.metrics = report.model_dump()
        record.total_input_tokens = total_input_tokens
        record.total_output_tokens = total_output_tokens
        record.total_cost_usd = sum(
            prediction.cost_usd
            for prediction in predictions
        )
        record.status = "completed"
        record.completed_at = datetime.now(timezone.utc)
        record.error_code = None

        await session.commit()
        await session.refresh(record)

        return _record_to_response(record)


    except Exception as exc:
        experiment_id = record.experiment_id

        await session.rollback()

        failed_record = await session.get(
            EvaluationExperiment,
            experiment_id,
        )

        if failed_record is not None:
            failed_record.status = "failed"

            if isinstance(exc, ProviderRequestError):
                failed_record.error_code = "PROVIDER_REQUEST_FAILED"
            elif isinstance(exc, ProviderResponseError):
                failed_record.error_code = "PROVIDER_RESPONSE_INVALID"
            else:
                failed_record.error_code = "EXPERIMENT_EXECUTION_FAILED"

            failed_record.completed_at = datetime.now(timezone.utc)

            try:
                await session.commit()
                await session.refresh(failed_record)
            except Exception:
                await session.rollback()

        raise ExperimentExecutionError(
            "Experiment execution failed. Check experiment history."
        ) from exc





async def get_experiment(
    session: AsyncSession,
    experiment_id: str,
) -> ExperimentResponse:
    """Retrieve a persisted experiment."""

    record = await session.get(
        EvaluationExperiment,
        experiment_id,
    )

    if record is None:
        raise ExperimentNotFoundError(
            f"Experiment '{experiment_id}' was not found."
        )

    return _record_to_response(record)



async def list_experiments(
    session: AsyncSession,
    *,
    use_case_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ExperimentListResponse:
    """Return paginated experiment history."""

    filters = []

    if use_case_id is not None:
        use_case = await session.get(UseCaseRecord, use_case_id)

        if use_case is None:
            raise UseCaseNotFoundError(
                f"Use case '{use_case_id}' was not found."
            )

        filters.append(
            EvaluationExperiment.use_case_id == use_case_id
        )

    total_result = await session.execute(
        select(func.count())
        .select_from(EvaluationExperiment)
        .where(*filters)
    )
    total = total_result.scalar_one()

    result = await session.execute(
        select(EvaluationExperiment)
        .where(*filters)
        .order_by(
            EvaluationExperiment.created_at.desc(),
            EvaluationExperiment.experiment_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    records = result.scalars().all()

    return ExperimentListResponse(
        items=[
            _record_to_response(record)
            for record in records
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
