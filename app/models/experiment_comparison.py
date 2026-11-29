
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.runner import EvaluationReport


class ExperimentComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment_a_id: str = Field(min_length=1, max_length=36)
    experiment_b_id: str = Field(min_length=1, max_length=36)


class ExperimentComparisonCandidate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    experiment_id: str
    candidate_id: str

    provider_name: str
    model_name: str

    prompt_version: str
    prompt_hash: str

    dataset_name: str
    metrics: EvaluationReport

    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    total_cost_usd: float | None = None

    completed_at: datetime


class ExperimentComparisonResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    use_case_id: str
    dataset_name: str

    candidate_a: ExperimentComparisonCandidate
    candidate_b: ExperimentComparisonCandidate

    differences_b_minus_a: dict[str, float]

    interpretation: dict[
        str,
        Literal["improved", "regressed", "unchanged"],
    ]

    generated_at: datetime

    limitations: list[str]
