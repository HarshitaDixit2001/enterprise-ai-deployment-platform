
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApplicationExecutionRecord
from app.services.application_registry import get_application


async def get_application_observability(
    db: AsyncSession,
    application_id: str,
    use_case_id: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> dict:
    """Return aggregated execution observability metrics."""

    await get_application(db, application_id)

    filters = [
        ApplicationExecutionRecord.application_id == application_id
    ]

    if use_case_id is not None:
        filters.append(
            ApplicationExecutionRecord.use_case_id == use_case_id
        )

    if start_time is not None:
        filters.append(
            ApplicationExecutionRecord.started_at >= start_time
        )

    if end_time is not None:
        filters.append(
            ApplicationExecutionRecord.started_at <= end_time
        )

    statement = select(
        func.count(
            ApplicationExecutionRecord.execution_id
        ).label("total_executions"),
        func.sum(
            case(
                (
                    ApplicationExecutionRecord.status == "succeeded",
                    1,
                ),
                else_=0,
            )
        ).label("successful_executions"),
        func.sum(
            case(
                (
                    ApplicationExecutionRecord.status == "failed",
                    1,
                ),
                else_=0,
            )
        ).label("failed_executions"),
        func.avg(
            ApplicationExecutionRecord.latency_ms
        ).label("average_latency_ms"),
        func.max(
            ApplicationExecutionRecord.latency_ms
        ).label("max_latency_ms"),
        func.sum(
            func.coalesce(
                ApplicationExecutionRecord.input_tokens, 0
            )
        ).label("total_input_tokens"),
        func.sum(
            func.coalesce(
                ApplicationExecutionRecord.output_tokens, 0
            )
        ).label("total_output_tokens"),
        func.sum(
            func.coalesce(
                ApplicationExecutionRecord.cost, 0.0
            )
        ).label("total_cost"),
    ).where(*filters)

    result = await db.execute(statement)
    row = result.one()

    total = row.total_executions or 0
    successful = row.successful_executions or 0
    failed = row.failed_executions or 0

    return {
        "application_id": application_id,
        "use_case_id": use_case_id,
        "start_time": start_time,
        "end_time": end_time,
        "total_executions": total,
        "successful_executions": successful,
        "failed_executions": failed,
        "success_rate": round(successful / total, 4) if total else 0.0,
        "failure_rate": round(failed / total, 4) if total else 0.0,
        "average_latency_ms": round(
            row.average_latency_ms or 0.0, 2
        ),
        "max_latency_ms": round(row.max_latency_ms or 0.0, 2),
        "total_input_tokens": row.total_input_tokens or 0,
        "total_output_tokens": row.total_output_tokens or 0,
        "total_cost": round(row.total_cost or 0.0, 6),
    }
