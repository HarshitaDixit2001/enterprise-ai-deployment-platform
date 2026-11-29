
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApplicationExecutionRequest(BaseModel):
    """Canonical request sent by the platform to an AI application."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    request_id: str = Field(min_length=1, max_length=100)
    use_case_id: str = Field(min_length=3, max_length=100)
    input: dict[str, Any]
    context: dict[str, Any] = Field(default_factory=dict)


class ApplicationExecutionResponse(BaseModel):
    """Canonical execution result returned by an AI application."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    request_id: str = Field(min_length=1, max_length=100)
    status: Literal["succeeded", "failed"]
    output: dict[str, Any] | None = None
    error_code: str | None = Field(default=None, max_length=100)
    error_message: str | None = Field(default=None, max_length=1000)
    latency_ms: float = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cost: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_execution_result(self):
        if self.status == "succeeded" and self.output is None:
            raise ValueError(
                "Successful execution must include an output."
            )

        if self.status == "failed" and self.output is not None:
            raise ValueError(
                "Failed execution cannot include a successful output."
            )

        return self


class ApplicationExecutionHistoryItem(BaseModel):
    """Safe metadata representation of a persisted application execution."""

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        allow_inf_nan=False,
    )

    execution_id: str
    request_id: str
    application_id: str
    use_case_id: str
    status: Literal["succeeded", "failed"]
    latency_ms: float = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cost: float | None = Field(default=None, ge=0)
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class ApplicationExecutionHistoryResponse(BaseModel):
    """Paginated execution history for one registered application."""

    model_config = ConfigDict(extra="forbid")

    items: list[ApplicationExecutionHistoryItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class ApplicationHealthResponse(BaseModel):
    """Standard health-check result for a registered AI application."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["healthy", "degraded", "unhealthy"]
    application_version: str | None = None
    checked_at: datetime
    details: dict[str, Any] = Field(default_factory=dict)



class ApplicationObservabilityResponse(BaseModel):
    """Aggregated operational metrics for a registered AI application."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    application_id: str
    use_case_id: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None

    total_executions: int = Field(ge=0)
    successful_executions: int = Field(ge=0)
    failed_executions: int = Field(ge=0)

    success_rate: float = Field(ge=0, le=1)
    failure_rate: float = Field(ge=0, le=1)

    average_latency_ms: float = Field(ge=0)
    max_latency_ms: float = Field(ge=0)

    total_input_tokens: int = Field(ge=0)
    total_output_tokens: int = Field(ge=0)
    total_cost: float = Field(ge=0)


class ApplicationObservabilityQuery(BaseModel):
    """Validated filters for application observability queries."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    use_case_id: str | None = Field(default=None, min_length=3, max_length=100)
    start_time: datetime | None = None
    end_time: datetime | None = None

    @model_validator(mode="after")
    def validate_time_range(self):
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time > self.end_time
        ):
            raise ValueError("start_time must be before or equal to end_time.")

        return self
