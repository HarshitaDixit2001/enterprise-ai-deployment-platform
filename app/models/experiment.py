
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.experiment_config import (
    ProviderConfig,
    PromptConfig,
)
from app.evaluation.runner import EvaluationReport


class ExperimentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1, max_length=100)
    provider: ProviderConfig
    prompt: PromptConfig

class ExperimentResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    experiment_id: str
    use_case_id: str
    candidate_id: str

    provider_name: str
    provider_base_url: str
    model_name: str

    prompt_version: str
    prompt_hash: str
    prompt_template: str

    dataset_name: str

    status: Literal[
        "pending",
        "running",
        "completed",
        "failed",
    ]

    total_cases: int = Field(ge=0)
    completed_cases: int = Field(ge=0)

    metrics: EvaluationReport | None = None

    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    total_cost_usd: float | None = None

    error_code: str | None = None

    created_at: datetime
    completed_at: datetime | None = None


class ExperimentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ExperimentResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
