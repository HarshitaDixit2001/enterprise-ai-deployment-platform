
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ReleaseDecision(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    candidate_id: str = Field(min_length=1, max_length=100)
    decision: Literal["approved", "rejected"]
    reasons: list[str] = Field(default_factory=list)
    checks: dict[str, bool]
    evaluated_metrics: dict[str, float | None]
