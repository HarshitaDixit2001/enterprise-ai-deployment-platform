
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.integrations.registry import AdapterNotFoundError
from app.models.application import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
)
from app.models.integration import (
    ApplicationExecutionHistoryResponse,
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
    ApplicationObservabilityResponse,
)
from app.models.use_case import UseCaseConfig
from app.services.application_registry import (
    ApplicationAlreadyExistsError,
    ApplicationNotFoundError,
    get_application,
    list_applications,
    register_application,
    update_application,
)
from app.services.execution_history import (
    get_application_execution_history,
)
from app.services.integration_service import (
    ApplicationNotActiveError,
    ApplicationResponseMismatchError,
    UseCaseApplicationMismatchError,
    check_application_health,
    execute_application_request,
)
from app.services.use_case_registry import (
    ApplicationNotFoundError as UseCaseApplicationNotFoundError,
    UseCaseNotFoundError,
    list_application_use_cases,
)
from app.services.execution_observability import (
    get_application_observability,
)

router = APIRouter(prefix="/applications", tags=["Applications"])


@router.post(
    "",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_application(
    data: ApplicationCreate,
    session: AsyncSession = Depends(get_db),
) -> ApplicationResponse:
    try:
        return await register_application(session, data)
    except ApplicationAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[ApplicationResponse])
async def get_applications(
    session: AsyncSession = Depends(get_db),
) -> list[ApplicationResponse]:
    return await list_applications(session)


@router.get(
    "/{application_id}/observability",
    response_model=ApplicationObservabilityResponse,
)
async def get_application_observability_metrics(
    application_id: str,
    use_case_id: str | None = Query(default=None),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> ApplicationObservabilityResponse:
    if (
        start_time is not None
        and end_time is not None
        and start_time > end_time
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_time must be earlier than or equal to end_time.",
        )

    try:
        return await get_application_observability(
            db=session,
            application_id=application_id,
            use_case_id=use_case_id,
            start_time=start_time,
            end_time=end_time,
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

@router.post(
    "/{application_id}/execute",
    response_model=ApplicationExecutionResponse,
)
async def execute_application(
    application_id: str,
    request: ApplicationExecutionRequest,
    session: AsyncSession = Depends(get_db),
) -> ApplicationExecutionResponse:
    try:
        return await execute_application_request(
            session=session,
            application_id=application_id,
            request=request,
        )

    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except ApplicationNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    except UseCaseApplicationMismatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    except AdapterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No execution adapter is available for this application.",
        ) from exc

    except ApplicationResponseMismatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The application returned a mismatched request ID.",
        ) from exc


@router.get(
    "/{application_id}/executions",
    response_model=ApplicationExecutionHistoryResponse,
)
async def get_application_executions(
    application_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    execution_status: Literal["succeeded", "failed"] | None = Query(
        default=None,
        alias="status",
    ),
    session: AsyncSession = Depends(get_db),
) -> ApplicationExecutionHistoryResponse:
    try:
        return await get_application_execution_history(
            session=session,
            application_id=application_id,
            limit=limit,
            offset=offset,
            execution_status=execution_status,
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{application_id}/health",
    response_model=ApplicationHealthResponse,
)
async def get_application_health(
    application_id: str,
    session: AsyncSession = Depends(get_db),
) -> ApplicationHealthResponse:
    try:
        return await check_application_health(
            session,
            application_id,
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except AdapterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No health-check adapter is available for this application.",
        ) from exc


@router.get(
    "/{application_id}/use-cases",
    response_model=list[UseCaseConfig],
)
async def get_application_use_cases(
    application_id: str,
    session: AsyncSession = Depends(get_db),
) -> list[UseCaseConfig]:
    try:
        return await list_application_use_cases(
            session,
            application_id,
        )
    except UseCaseApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{application_id}",
    response_model=ApplicationResponse,
)
async def get_application_by_id(
    application_id: str,
    session: AsyncSession = Depends(get_db),
) -> ApplicationResponse:
    try:
        return await get_application(session, application_id)
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch(
    "/{application_id}",
    response_model=ApplicationResponse,
)
async def patch_application(
    application_id: str,
    data: ApplicationUpdate,
    session: AsyncSession = Depends(get_db),
) -> ApplicationResponse:
    try:
        return await update_application(session, application_id, data)
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
