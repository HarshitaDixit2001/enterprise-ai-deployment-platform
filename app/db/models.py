
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Application(Base):
    __tablename__ = "applications"

    application_id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    application_version: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="1.0.0",
    )
    contract_version: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="1.0",
    )
    integration_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    capabilities: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="registered",
    )
    application_metadata: Mapped[dict] = mapped_column(
        "metadata",
        JSON,
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    use_cases: Mapped[list["UseCaseRecord"]] = relationship(
        back_populates="application",
        passive_deletes="all",
    )


class UseCaseRecord(Base):
    __tablename__ = "use_cases"

    use_case_id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )
    application_id: Mapped[str | None] = mapped_column(
        String(100),
        ForeignKey("applications.application_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_objective: Mapped[str] = mapped_column(Text, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    evaluation_dataset: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    criteria: Mapped[dict] = mapped_column(JSON, nullable=False)
    requires_human_approval: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    application: Mapped[Application | None] = relationship(
        back_populates="use_cases",
    )

    evaluation_experiments: Mapped[list["EvaluationExperiment"]] = relationship(
        back_populates="use_case",
        passive_deletes="all",
    )

class ApplicationExecutionRecord(Base):
    __tablename__ = "application_executions"

    execution_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    request_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    application_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("applications.application_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    use_case_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("use_cases.use_case_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    latency_ms: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
    )
    input_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    output_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    cost: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

class EvaluationExperiment(Base):
    __tablename__ = "evaluation_experiments"

    experiment_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    use_case_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("use_cases.use_case_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    candidate_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    provider_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    provider_base_url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    model_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    prompt_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    prompt_template: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    prompt_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    dataset_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    provider_config: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )

    metrics: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        index=True,
    )

    total_cases: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    completed_cases: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    total_input_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    total_output_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    total_cost_usd: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    use_case: Mapped["UseCaseRecord"] = relationship(
        back_populates="evaluation_experiments",
    )

class DeploymentRecord(Base):
    __tablename__ = "deployment_records"

    deployment_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    use_case_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("use_cases.use_case_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    candidate_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    experiment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "evaluation_experiments.experiment_id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )
    release_approved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    human_approval_granted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    decision: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    reasons: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    checks: Mapped[dict[str, bool]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )