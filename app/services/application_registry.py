
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application
from app.models.application import ApplicationCreate, ApplicationUpdate


class ApplicationAlreadyExistsError(Exception):
    """Raised when an application ID is already registered."""


class ApplicationNotFoundError(Exception):
    """Raised when an application does not exist."""


def _is_application_id_conflict(exc: IntegrityError) -> bool:
    """Identify a duplicate application primary-key violation."""

    original_error = exc.orig

    # PostgreSQL constraint identification.
    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(
        diagnostic,
        "constraint_name",
        None,
    )

    if constraint_name == "applications_pkey":
        return True

    # SQLite constraint identification.
    error_message = str(original_error).lower()

    return (
        "unique constraint failed: applications.application_id"
        in error_message
        or "primary key constraint failed: applications.application_id"
        in error_message
    )


async def register_application(
    session: AsyncSession,
    data: ApplicationCreate,
) -> Application:
    """Register a new AI application."""

    application = Application(
        application_id=data.application_id,
        name=data.name,
        description=data.description,
        application_version=data.application_version,
        contract_version=data.contract_version,
        integration_type=data.integration_type,
        capabilities=data.capabilities,
        status=data.status,
        application_metadata=data.metadata,
    )

    session.add(application)

    try:
        await session.commit()
        await session.refresh(application)

    except IntegrityError as exc:
        await session.rollback()

        if _is_application_id_conflict(exc):
            raise ApplicationAlreadyExistsError(
                f"Application '{data.application_id}' already exists."
            ) from exc

        raise

    return application


async def get_application(
    session: AsyncSession,
    application_id: str,
) -> Application:
    """Retrieve an application by its ID."""

    application = await session.get(Application, application_id)

    if application is None:
        raise ApplicationNotFoundError(
            f"Application '{application_id}' was not found."
        )

    return application


async def list_applications(
    session: AsyncSession,
) -> list[Application]:
    """Return all registered applications."""

    result = await session.execute(
        select(Application).order_by(Application.created_at.desc())
    )

    return list(result.scalars().all())


async def update_application(
    session: AsyncSession,
    application_id: str,
    data: ApplicationUpdate,
) -> Application:
    """Update only the fields explicitly provided."""

    application = await get_application(session, application_id)

    updates = data.model_dump(
        exclude_unset=True,
        exclude_none=True,
    )

    for field, value in updates.items():
        if field == "metadata":
            application.application_metadata = value
        else:
            setattr(application, field, value)

    try:
        await session.commit()
        await session.refresh(application)

    except IntegrityError:
        await session.rollback()
        raise

    return application
