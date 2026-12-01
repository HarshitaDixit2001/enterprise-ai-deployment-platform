
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.evaluation.dataset import load_named_dataset
from app.evaluation.health_check import check_evaluation_health
from app.evaluation.provider_predictor import predict_with_provider
from app.evaluation.runner import evaluate_predictions
from app.evaluation.summary import (
    REPORT_FILES,
    generate_evaluation_summary,
)
from app.models.evaluation_request import ReleaseEvaluationRequest
from app.models.release import ReleaseDecision
from app.services.audit_service import (
    list_release_decisions,
    record_release_decision,
)
from app.services.release_gate import evaluate_release
from app.services.use_case_registry import (
    UseCaseNotFoundError,
    get_use_case as get_registered_use_case,
)
from pydantic import ValidationError

from app.services.experiment_service import (
    ExperimentNotFoundError,
    get_experiment,
)
from pydantic import ValidationError
from app.models.audit import AuditRecord

router = APIRouter(prefix="/evaluations", tags=["Evaluations"])


@router.get("/summary")
async def get_evaluation_summary() -> dict[str, Any]:
    return generate_evaluation_summary()


@router.get("/health")
async def get_evaluation_health() -> JSONResponse:
    result = check_evaluation_health()
    status_code = 200 if result["status"] == "healthy" else 503

    return JSONResponse(
        status_code=status_code,
        content=result,
    )


@router.post(
    "/{use_case_id}/release-decision",
    response_model=ReleaseDecision,
)
async def create_release_decision(
    use_case_id: str,
    request: ReleaseEvaluationRequest,
    session: AsyncSession = Depends(get_db),
) -> ReleaseDecision:
    try:
        config = await get_registered_use_case(session, use_case_id)
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    try:
        cases = load_named_dataset(config.evaluation_dataset)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    try:
        report = evaluate_predictions(cases, request.predictions)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    decision = evaluate_release(
        candidate_id=request.candidate_id,
        report=report,
        config=config,
    )

    record_release_decision(
        decision=decision.model_dump(),
        use_case_id=use_case_id,
    )

    return decision


@router.post(
    "/{use_case_id}/experiments/{experiment_id}/release-decision",
    response_model=ReleaseDecision,
)
async def create_experiment_release_decision(
    use_case_id: str,
    experiment_id: str,
    session: AsyncSession = Depends(get_db),
) -> ReleaseDecision:
    try:
        config = await get_registered_use_case(session, use_case_id)
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    try:
        experiment = await get_experiment(
            session=session,
            experiment_id=experiment_id,
        )
    except ExperimentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Experiment not found.",
        ) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Experiment metrics are invalid.",
        ) from exc

    if experiment.use_case_id != use_case_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Experiment does not belong to this use case.",
        )

    if experiment.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only completed experiments can be evaluated for release.",
        )

    if experiment.dataset_name != config.evaluation_dataset:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Experiment dataset does not match the registered use case.",
        )

    if experiment.metrics is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Completed experiment has no evaluation metrics.",
        )

    decision = evaluate_release(
        candidate_id=experiment.candidate_id,
        report=experiment.metrics,
        config=config,
    )

    record_release_decision(
        decision=decision.model_dump(),
        use_case_id=use_case_id,
        experiment_id=experiment_id,
    )

    return decision

@router.post(
    "/{use_case_id}/provider-release-decision",
    response_model=ReleaseDecision,
)
async def create_provider_release_decision(
    use_case_id: str,
    candidate_id: str = Query(min_length=1, max_length=100),
    session: AsyncSession = Depends(get_db),
) -> ReleaseDecision:
    try:
        config = await get_registered_use_case(session, use_case_id)
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    try:
        cases = load_named_dataset(config.evaluation_dataset)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    try:
        predictions = [
            predict_with_provider(case)
            for case in cases
        ]
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Provider evaluation failed. Check provider configuration, "
                "availability, response format, and token-pricing settings."
            ),
        ) from exc

    try:
        report = evaluate_predictions(cases, predictions)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    decision = evaluate_release(
        candidate_id=candidate_id,
        report=report,
        config=config,
    )

    record_release_decision(
        decision=decision.model_dump(),
        use_case_id=use_case_id,
    )

    return decision


@router.get(
    "/{use_case_id}/history",
    response_model=list[AuditRecord],
)
async def get_release_history(
    use_case_id: str,
    session: AsyncSession = Depends(get_db),
) -> list[AuditRecord]:
    try:
        await get_registered_use_case(session, use_case_id)
    except UseCaseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Use case not found.",
        ) from exc

    records = list_release_decisions(use_case_id)

    return [
        AuditRecord.model_validate(record)
        for record in records
    ]


@router.get("/reports/{report_name}")
async def get_evaluation_report(report_name: str) -> dict[str, Any]:
    report_path = REPORT_FILES.get(report_name)

    if report_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation report not found.",
        )

    try:
        report_data = json.loads(report_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation report file not found.",
        ) from exc
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evaluation report could not be read.",
        ) from exc

    return report_data