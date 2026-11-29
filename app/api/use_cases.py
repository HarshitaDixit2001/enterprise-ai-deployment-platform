
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.use_case import UseCaseConfig

from app.services.use_case_registry import (
    ApplicationNotFoundError,
    UseCaseAlreadyExistsError,
    UseCaseNotFoundError,
    get_use_case as get_registered_use_case,
    list_use_cases as list_registered_use_cases,
    register_use_case,
)
router = APIRouter(prefix="/use-cases", tags=["Use Cases"])


@router.post(
    "",
    response_model=UseCaseConfig,
    status_code=status.HTTP_201_CREATED,
)
async def create_use_case(
    config: UseCaseConfig,
    session: AsyncSession = Depends(get_db),
) -> UseCaseConfig:
    try:
        return await register_use_case(session, config)
    except UseCaseAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A use case with this ID already exists.",
        ) from exc
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[UseCaseConfig])
async def list_use_cases(
    session: AsyncSession = Depends(get_db),
) -> list[UseCaseConfig]:
    return await list_registered_use_cases(session)


@router.get("/{use_case_id}", response_model=UseCaseConfig)
async def get_use_case(
    use_case_id: str,
    session: AsyncSession = Depends(get_db),
) -> UseCaseConfig:
    try:
        return await get_registered_use_case(
            session,
            use_case_id,
        )
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc
