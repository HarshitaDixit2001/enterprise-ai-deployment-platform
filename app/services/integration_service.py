
from datetime import datetime, timezone
from time import perf_counter

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApplicationExecutionRecord
from app.integrations.base import ApplicationAdapter
from app.integrations.registry import adapter_registry
from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)
from app.services.application_registry import get_application
from app.services.use_case_registry import get_use_case


class ApplicationNotActiveError(Exception):
    """Raised when an application is not active for execution."""


class ApplicationResponseMismatchError(Exception):
    """Raised when an application returns a mismatched request ID."""


class UseCaseApplicationMismatchError(Exception):
    """Raised when a use case does not belong to the requested application."""


async def resolve_application_adapter(
    session: AsyncSession,
    application_id: str,
) -> ApplicationAdapter:
    """Resolve the adapter associated with an active application."""

    application = await get_application(session, application_id)

    if application.status != "active":
        raise ApplicationNotActiveError(
            f"Application '{application_id}' is not active."
        )

    return adapter_registry.resolve(application.integration_type)


async def _persist_execution_record(
    session: AsyncSession,
    *,
    request: ApplicationExecutionRequest,
    application_id: str,
    status: str,
    started_at: datetime,
    latency_ms: float,
    response: ApplicationExecutionResponse | None = None,
    error: Exception | None = None,
) -> ApplicationExecutionRecord:
    """Persist safe execution metadata without raw inputs or outputs."""

    if response is not None:
        error_code = response.error_code
        error_message = response.error_message
    elif error is not None:
        error_code = type(error).__name__
        error_message = (
            "Application response request ID did not match "
            "the original request."
            if isinstance(error, ApplicationResponseMismatchError)
            else "Application adapter execution failed."
        )
    else:
        error_code = None
        error_message = None

    record = ApplicationExecutionRecord(
        request_id=request.request_id,
        application_id=application_id,
        use_case_id=request.use_case_id,
        status=status,
        latency_ms=max(0.0, latency_ms),
        input_tokens=response.input_tokens if response else None,
        output_tokens=response.output_tokens if response else None,
        cost=response.cost if response else None,
        error_code=error_code,
        error_message=error_message,
        started_at=started_at,
        completed_at=datetime.now(timezone.utc),
    )

    session.add(record)
    await session.commit()

    return record


async def execute_application_request(
    session: AsyncSession,
    application_id: str,
    request: ApplicationExecutionRequest,
) -> ApplicationExecutionResponse:
    """Validate ownership, execute a request, and persist its outcome."""

    adapter = await resolve_application_adapter(session, application_id)

    use_case = await get_use_case(session, request.use_case_id)

    if use_case.application_id != application_id:
        raise UseCaseApplicationMismatchError(
            f"Use case '{request.use_case_id}' is not associated "
            f"with application '{application_id}'."
        )

    started_at = datetime.now(timezone.utc)
    start_counter = perf_counter()

    try:
        response = await adapter.execute(request)
    except Exception as exc:
        measured_latency_ms = (perf_counter() - start_counter) * 1000

        await _persist_execution_record(
            session,
            request=request,
            application_id=application_id,
            status="failed",
            started_at=started_at,
            latency_ms=measured_latency_ms,
            error=exc,
        )
        raise

    if response.request_id != request.request_id:
        mismatch_error = ApplicationResponseMismatchError(
            "Application response request ID does not match "
            "the original request."
        )

        await _persist_execution_record(
            session,
            request=request,
            application_id=application_id,
            status="failed",
            started_at=started_at,
            latency_ms=(perf_counter() - start_counter) * 1000,
            error=mismatch_error,
        )

        raise mismatch_error

    await _persist_execution_record(
        session,
        request=request,
        application_id=application_id,
        status=response.status,
        started_at=started_at,
        latency_ms=response.latency_ms,
        response=response,
    )

    return response


async def check_application_health(
    session: AsyncSession,
    application_id: str,
) -> ApplicationHealthResponse:
    """
    Check the health of a registered application.

    Health checks are independent of execution status, so
    registered and inactive applications can also be checked.
    """

    application = await get_application(session, application_id)

    adapter = adapter_registry.resolve(application.integration_type)

    return await adapter.health_check()
