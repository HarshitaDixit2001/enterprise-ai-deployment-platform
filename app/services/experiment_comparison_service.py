
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EvaluationExperiment
from app.models.experiment_comparison import (
    ExperimentComparisonCandidate,
    ExperimentComparisonRequest,
    ExperimentComparisonResponse,
)


class ExperimentComparisonError(Exception):
    """Base exception for experiment comparison errors."""


class ExperimentComparisonNotFoundError(ExperimentComparisonError):
    """Raised when either experiment does not exist."""


class ExperimentComparisonValidationError(ExperimentComparisonError):
    """Raised when experiments cannot be compared."""


QUALITY_METRICS = (
    "task_success_rate",
    "category_accuracy",
    "priority_accuracy",
)

LOWER_IS_BETTER_METRICS = (
    "average_latency_ms",
    "average_cost_usd",
)



def _to_comparison_candidate(
    record: EvaluationExperiment,
) -> ExperimentComparisonCandidate:
    if record.metrics is None:
        raise ExperimentComparisonValidationError(
            "Completed experiment metrics are unavailable."
        )

    if record.completed_at is None:
        raise ExperimentComparisonValidationError(
            "Completed experiment timestamp is unavailable."
        )

    return ExperimentComparisonCandidate(
        experiment_id=record.experiment_id,
        candidate_id=record.candidate_id,
        provider_name=record.provider_name,
        model_name=record.model_name,
        prompt_version=record.prompt_version,
        prompt_hash=record.prompt_hash,
        dataset_name=record.dataset_name,
        metrics=record.metrics,
        total_input_tokens=record.total_input_tokens,
        total_output_tokens=record.total_output_tokens,
        total_cost_usd=record.total_cost_usd,
        completed_at=record.completed_at,
    )



def _interpret_difference(
    difference: float,
    *,
    lower_is_better: bool,
) -> str:
    if difference == 0:
        return "unchanged"

    improved = (
        difference < 0
        if lower_is_better
        else difference > 0
    )

    return "improved" if improved else "regressed"


async def compare_persisted_experiments(
    session: AsyncSession,
    request: ExperimentComparisonRequest,
) -> ExperimentComparisonResponse:
    """Compare two completed experiments without rerunning either candidate."""

    if request.experiment_a_id == request.experiment_b_id:
        raise ExperimentComparisonValidationError(
            "Two different experiments must be selected."
        )

    experiment_a = await session.get(
        EvaluationExperiment,
        request.experiment_a_id,
    )
    experiment_b = await session.get(
        EvaluationExperiment,
        request.experiment_b_id,
    )

    if experiment_a is None or experiment_b is None:
        raise ExperimentComparisonNotFoundError(
            "One or both experiments were not found."
        )

    if experiment_a.status != "completed":
        raise ExperimentComparisonValidationError(
            "Experiment A must have completed successfully."
        )

    if experiment_b.status != "completed":
        raise ExperimentComparisonValidationError(
            "Experiment B must have completed successfully."
        )

    if experiment_a.use_case_id != experiment_b.use_case_id:
        raise ExperimentComparisonValidationError(
            "Experiments must belong to the same use case."
        )

    if experiment_a.dataset_name != experiment_b.dataset_name:
        raise ExperimentComparisonValidationError(
            "Experiments must use the same evaluation dataset."
        )

    candidate_a = _to_comparison_candidate(experiment_a)
    candidate_b = _to_comparison_candidate(experiment_b)

    metrics_a = candidate_a.metrics.model_dump()
    metrics_b = candidate_b.metrics.model_dump()

    comparable_metrics = (
        *QUALITY_METRICS,
        *LOWER_IS_BETTER_METRICS,
    )

    differences = {
        metric: round(
            metrics_b[metric] - metrics_a[metric],
            6,
        )
        for metric in comparable_metrics
    }

    interpretations = {
        metric: _interpret_difference(
            differences[metric],
            lower_is_better=metric in LOWER_IS_BETTER_METRICS,
        )
        for metric in comparable_metrics
    }

    return ExperimentComparisonResponse(
        use_case_id=experiment_a.use_case_id,
        dataset_name=experiment_a.dataset_name,
        candidate_a=candidate_a,
        candidate_b=candidate_b,
        differences_b_minus_a=differences,
        interpretation=interpretations,
        generated_at=datetime.now(timezone.utc),
        limitations=[
            "Both experiments must use the same evaluation dataset.",
            "Metric differences do not establish statistical significance.",
            "Results reflect the evaluation conditions at experiment execution time.",
            "Lower latency and cost are preferable; higher quality scores are preferable.",
        ],
    )
