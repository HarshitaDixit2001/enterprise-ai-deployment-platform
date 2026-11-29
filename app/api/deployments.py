from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.deployment import DeploymentDecision, DeploymentRequest
from app.services.audit_service import list_release_decisions
from app.services.deployment_history import record_deployment_decision
from app.services.deployment_policy import evaluate_deployment_policy
from app.services.use_case_registry import (
    UseCaseNotFoundError,
    get_use_case as get_registered_use_case,
)
from app.models.deployment import (
    DeploymentDecision,
    DeploymentHistoryResponse,
    DeploymentRequest,
)
from app.services.deployment_history import (
    list_deployment_decisions,
    record_deployment_decision,
)
from app.services.deployment_history import (
    count_deployment_decisions,
    list_deployment_decisions,
    record_deployment_decision,
)

router = APIRouter(prefix="/deployments", tags=["Deployments"])


@router.post(
    "/{use_case_id}/policy-check",
    response_model=DeploymentDecision,
)
async def check_deployment_policy(
    use_case_id: str,
    request: DeploymentRequest,
    session: AsyncSession = Depends(get_db),
) -> DeploymentDecision:
    try:
        config = await get_registered_use_case(session, use_case_id)
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    history = list_release_decisions(use_case_id)

    matching_records = [
        record
        for record in history
        if record.get("candidate_id") == request.candidate_id
    ]

    release_approved = (
        matching_records[-1].get("decision") == "approved"
        if matching_records
        else False
    )

    decision = evaluate_deployment_policy(
        candidate_id=request.candidate_id,
        release_approved=release_approved,
        human_approval_granted=request.human_approval_granted,
        config=config,
    )

    await record_deployment_decision(
        session,
        use_case_id=use_case_id,
        candidate_id=request.candidate_id,
        release_approved=release_approved,
        human_approval_granted=request.human_approval_granted,
        decision=decision.decision,
        reasons=decision.reasons,
        checks=decision.checks,
    )

    return decision

@router.get(
    "/{use_case_id}/history",
    response_model=DeploymentHistoryResponse,
)
async def get_deployment_history(
    use_case_id: str,
    candidate_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_db),
) -> DeploymentHistoryResponse:
    try:
        await get_registered_use_case(session, use_case_id)
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Limit must be between 1 and 100.",
        )

    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Offset must be non-negative.",
        )

    records = await list_deployment_decisions(
        session,
        use_case_id,
        candidate_id=candidate_id,
        limit=limit,
        offset=offset,
    )
    total = await count_deployment_decisions(
        session,
        use_case_id,
        candidate_id=candidate_id,
    )
    return DeploymentHistoryResponse(
        items=records,
        total=total,
        limit=limit,
        offset=offset,
    )