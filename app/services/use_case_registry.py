
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application, UseCaseRecord
from app.models.use_case import UseCaseConfig


class UseCaseAlreadyExistsError(Exception):
    """Raised when a use-case ID is already registered."""


class UseCaseNotFoundError(Exception):
    """Raised when a use case does not exist."""


class ApplicationNotFoundError(Exception):
    """Raised when the associated application does not exist."""


def _is_use_case_id_conflict(exc: IntegrityError) -> bool:
    """Identify a duplicate use-case primary-key violation."""

    original_error = exc.orig

    # PostgreSQL constraint identification.
    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(
        diagnostic,
        "constraint_name",
        None,
    )

    if constraint_name == "use_cases_pkey":
        return True

    # SQLite constraint identification.
    error_message = str(original_error).lower()

    return (
        "unique constraint failed: use_cases.use_case_id"
        in error_message
        or "primary key constraint failed: use_cases.use_case_id"
        in error_message
    )


def record_to_config(record: UseCaseRecord) -> UseCaseConfig:
    """Convert a database record into the domain model."""

    return UseCaseConfig(
        use_case_id=record.use_case_id,
        application_id=record.application_id,
        name=record.name,
        business_objective=record.business_objective,
        risk_level=record.risk_level,
        evaluation_dataset=record.evaluation_dataset,
        criteria=record.criteria,
        requires_human_approval=record.requires_human_approval,
    )


async def register_use_case(
    session: AsyncSession,
    config: UseCaseConfig,
) -> UseCaseConfig:
    """Persist a use case and return its validated configuration."""

    if config.application_id is not None:
        application = await session.get(
            Application,
            config.application_id,
        )

        if application is None:
            raise ApplicationNotFoundError(
                f"Application '{config.application_id}' was not found."
            )

    record = UseCaseRecord(
        use_case_id=config.use_case_id,
        application_id=config.application_id,
        name=config.name,
        business_objective=config.business_objective,
        risk_level=config.risk_level,
        evaluation_dataset=config.evaluation_dataset,
        criteria=config.criteria.model_dump(),
        requires_human_approval=config.requires_human_approval,
    )

    session.add(record)

    try:
        await session.commit()
        await session.refresh(record)

    except IntegrityError as exc:
        await session.rollback()

        if _is_use_case_id_conflict(exc):
            raise UseCaseAlreadyExistsError(
                f"Use case '{config.use_case_id}' already exists."
            ) from exc

        raise

    return record_to_config(record)


async def get_use_case(
    session: AsyncSession,
    use_case_id: str,
) -> UseCaseConfig:
    """Retrieve one registered use case."""

    record = await session.get(UseCaseRecord, use_case_id)

    if record is None:
        raise UseCaseNotFoundError(
            f"Use case '{use_case_id}' was not found."
        )

    return record_to_config(record)


async def list_use_cases(
    session: AsyncSession,
) -> list[UseCaseConfig]:
    """Return all registered use cases."""

    result = await session.execute(
        select(UseCaseRecord).order_by(
            UseCaseRecord.created_at.desc()
        )
    )

    return [
        record_to_config(record)
        for record in result.scalars().all()
    ]


async def list_application_use_cases(
    session: AsyncSession,
    application_id: str,
) -> list[UseCaseConfig]:
    """Return use cases associated with an application."""

    application = await session.get(Application, application_id)

    if application is None:
        raise ApplicationNotFoundError(
            f"Application '{application_id}' was not found."
        )

    result = await session.execute(
        select(UseCaseRecord)
        .where(UseCaseRecord.application_id == application_id)
        .order_by(UseCaseRecord.created_at.desc())
    )

    return [
        record_to_config(record)
        for record in result.scalars().all()
    ]
