
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from uuid import UUID

class DeploymentRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    candidate_id: str = Field(min_length=1, max_length=100)
    human_approval_granted: bool = False


class DeploymentDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    decision: Literal["permitted", "blocked"]
    reasons: list[str] = Field(default_factory=list)
    checks: dict[str, bool]

class DeploymentHistoryItem(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        from_attributes=True,
    )

    deployment_id: UUID
    use_case_id: str
    candidate_id: str
    release_approved: bool
    human_approval_granted: bool
    decision: Literal["permitted", "blocked"]
    reasons: list[str]
    checks: dict[str, bool]
    created_at: datetime


class DeploymentHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[DeploymentHistoryItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)