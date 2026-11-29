from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.experiment import (
    ExperimentCreateRequest,
    ExperimentListResponse,
    ExperimentResponse,
)
from app.services.experiment_service import (
    ExperimentExecutionError,
    ExperimentNotFoundError,
    create_experiment,
    get_experiment,
    list_experiments,
)
from app.services.use_case_registry import UseCaseNotFoundError
from app.models.experiment_comparison import (
    ExperimentComparisonRequest,
    ExperimentComparisonResponse,
)
from app.services.experiment_comparison_service import (
    ExperimentComparisonNotFoundError,
    ExperimentComparisonValidationError,
    compare_persisted_experiments,
)

router = APIRouter(
    tags=["Experiments"],
)


@router.post(
    "/use-cases/{use_case_id}/experiments",
    response_model=ExperimentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_use_case_experiment(
    use_case_id: str,
    request: ExperimentCreateRequest,
    session: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    try:
        return await create_experiment(
            session=session,
            use_case_id=use_case_id,
            request=request,
        )

    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    except ExperimentExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Experiment execution failed. Check experiment history.",
        ) from exc


@router.get(
    "/experiments",
    response_model=ExperimentListResponse,
)
async def get_experiments(
    use_case_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> ExperimentListResponse:
    try:
        return await list_experiments(
            session=session,
            use_case_id=use_case_id,
            limit=limit,
            offset=offset,
        )

    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc


@router.get(
    "/experiments/{experiment_id}",
    response_model=ExperimentResponse,
)
async def get_experiment_by_id(
    experiment_id: str,
    session: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    try:
        return await get_experiment(
            session=session,
            experiment_id=experiment_id,
        )

    except ExperimentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Experiment not found.",
        ) from exc

@router.post(
    "/experiments/compare",
    response_model=ExperimentComparisonResponse,
)
async def compare_experiments(
    request: ExperimentComparisonRequest,
    session: AsyncSession = Depends(get_db),
) -> ExperimentComparisonResponse:
    try:
        return await compare_persisted_experiments(
            session=session,
            request=request,
        )

    except ExperimentComparisonNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both experiments were not found.",
        ) from exc

    except ExperimentComparisonValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc