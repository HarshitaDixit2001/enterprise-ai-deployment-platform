
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApplicationExecutionRecord
from app.models.integration import (
    ApplicationExecutionHistoryItem,
    ApplicationExecutionHistoryResponse,
)
from app.services.application_registry import (
    ApplicationNotFoundError,
    get_application,
)


async def get_application_execution_history(
    session: AsyncSession,
    application_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
    execution_status: Literal["succeeded", "failed"] | None = None,
) -> ApplicationExecutionHistoryResponse:
    """Return paginated execution metadata for a registered application."""

    # Confirm that the application exists.
    await get_application(session, application_id)

    filters = [
        ApplicationExecutionRecord.application_id == application_id
    ]

    if execution_status is not None:
        filters.append(
            ApplicationExecutionRecord.status == execution_status
        )

    total_statement = (
        select(func.count())
        .select_from(ApplicationExecutionRecord)
        .where(*filters)
    )

    total_result = await session.execute(total_statement)
    total = total_result.scalar_one()

    history_statement = (
        select(ApplicationExecutionRecord)
        .where(*filters)
        .order_by(
            ApplicationExecutionRecord.started_at.desc(),
            ApplicationExecutionRecord.execution_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    history_result = await session.execute(history_statement)
    records = history_result.scalars().all()

    items = [
        ApplicationExecutionHistoryItem.model_validate(record)
        for record in records
    ]

    return ApplicationExecutionHistoryResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )
