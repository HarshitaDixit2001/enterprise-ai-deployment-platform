from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DeploymentRecord


async def record_deployment_decision(
    session: AsyncSession,
    *,
    use_case_id: str,
    candidate_id: str,
    release_approved: bool,
    human_approval_granted: bool,
    decision: str,
    reasons: list[str],
    checks: dict[str, bool],
    experiment_id: str | None = None,
) -> DeploymentRecord:
    record = DeploymentRecord(
        use_case_id=use_case_id,
        candidate_id=candidate_id,
        release_approved=release_approved,
        human_approval_granted=human_approval_granted,
        decision=decision,
        reasons=reasons,
        checks=checks,
        experiment_id=experiment_id,
    )

    session.add(record)
    await session.commit()
    await session.refresh(record)

    return record


async def list_deployment_decisions(
    session: AsyncSession,
    use_case_id: str,
    *,
    candidate_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DeploymentRecord]:
    statement = (
        select(DeploymentRecord)
        .where(DeploymentRecord.use_case_id == use_case_id)
        .order_by(
            DeploymentRecord.created_at.desc(),
            DeploymentRecord.deployment_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    if candidate_id is not None:
        statement = statement.where(
            DeploymentRecord.candidate_id == candidate_id
        )

    result = await session.execute(statement)
    return list(result.scalars().all())

async def count_deployment_decisions(
    session: AsyncSession,
    use_case_id: str,
    *,
    candidate_id: str | None = None,
) -> int:
    statement = (
        select(func.count())
        .select_from(DeploymentRecord)
        .where(DeploymentRecord.use_case_id == use_case_id)
    )

    if candidate_id is not None:
        statement = statement.where(
            DeploymentRecord.candidate_id == candidate_id
        )

    result = await session.execute(statement)
    return result.scalar_one()