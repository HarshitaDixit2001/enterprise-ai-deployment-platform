
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.database import Base
from app.db.models import (
    Application,
    ApplicationExecutionRecord,
    UseCaseRecord,
)
from app.services.execution_observability import (
    get_application_observability,
)


def run_observability_query(
    executions,
    use_case_id=None,
    start_time=None,
    end_time=None,
):
    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:"
        )

        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)

            session_factory = async_sessionmaker(
                engine,
                expire_on_commit=False,
            )

            async with session_factory() as session:
                session.add(
                    Application(
                        application_id="test-app",
                        name="Test Application",
                        description="Observability test application",
                        integration_type="rest_api",
                        capabilities=[],
                        application_metadata={},
                    )
                )

                use_case_ids = {
                    item.get("use_case_id", "test-use-case")
                    for item in executions
                }

                if use_case_id is not None:
                    use_case_ids.add(use_case_id)

                for current_use_case_id in use_case_ids:
                    session.add(
                        UseCaseRecord(
                            use_case_id=current_use_case_id,
                            application_id="test-app",
                            name="Test Use Case",
                            business_objective="Test observability",
                            risk_level="low",
                            evaluation_dataset="test-dataset",
                            criteria={},
                        )
                    )

                await session.flush()

                for index, item in enumerate(executions):
                    session.add(
                        ApplicationExecutionRecord(
                            request_id=f"request-{index}",
                            application_id="test-app",
                            use_case_id=item.get(
                                "use_case_id", "test-use-case"
                            ),
                            status=item.get("status", "succeeded"),
                            latency_ms=item.get("latency_ms", 100.0),
                            input_tokens=item.get("input_tokens"),
                            output_tokens=item.get("output_tokens"),
                            cost=item.get("cost"),
                            started_at=item.get(
                                "started_at",
                                datetime.now(timezone.utc),
                            ),
                        )
                    )

                await session.commit()

                return await get_application_observability(
                    session,
                    "test-app",
                    use_case_id=use_case_id,
                    start_time=start_time,
                    end_time=end_time,
                )
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_observability_returns_aggregated_metrics():
    result = run_observability_query(
        [
            {
                "status": "succeeded",
                "latency_ms": 100,
                "input_tokens": 10,
                "output_tokens": 20,
                "cost": 0.01,
            },
            {
                "status": "failed",
                "latency_ms": 200,
                "input_tokens": 5,
                "output_tokens": 0,
                "cost": 0.02,
            },
        ]
    )

    assert result["total_executions"] == 2
    assert result["successful_executions"] == 1
    assert result["failed_executions"] == 1
    assert result["success_rate"] == 0.5
    assert result["failure_rate"] == 0.5
    assert result["average_latency_ms"] == 150
    assert result["max_latency_ms"] == 200
    assert result["total_input_tokens"] == 15
    assert result["total_output_tokens"] == 20
    assert result["total_cost"] == 0.03


def test_observability_filters_by_use_case():
    result = run_observability_query(
        [
            {"use_case_id": "case-one"},
            {"use_case_id": "case-two"},
        ],
        use_case_id="case-one",
    )

    assert result["total_executions"] == 1
    assert result["use_case_id"] == "case-one"


def test_observability_filters_by_time_range():
    now = datetime.now(timezone.utc)

    result = run_observability_query(
        [
            {"started_at": now - timedelta(days=2)},
            {"started_at": now},
        ],
        start_time=now - timedelta(hours=1),
        end_time=now + timedelta(hours=1),
    )

    assert result["total_executions"] == 1


def test_observability_returns_zero_metrics_when_empty():
    result = run_observability_query([])

    assert result["total_executions"] == 0
    assert result["successful_executions"] == 0
    assert result["failed_executions"] == 0
    assert result["success_rate"] == 0
    assert result["failure_rate"] == 0
    assert result["average_latency_ms"] == 0
    assert result["max_latency_ms"] == 0
    assert result["total_input_tokens"] == 0
    assert result["total_output_tokens"] == 0
    assert result["total_cost"] == 0


def test_observability_validates_application():
    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:"
        )

        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)

            session_factory = async_sessionmaker(engine)

            async with session_factory() as session:
                with pytest.raises(Exception):
                    await get_application_observability(
                        session,
                        "missing-app",
                    )
        finally:
            await engine.dispose()

    asyncio.run(run())
