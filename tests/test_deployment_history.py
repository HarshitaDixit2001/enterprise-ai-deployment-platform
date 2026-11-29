import asyncio

import pytest
from fastapi.testclient import TestClient

from app.db.models import DeploymentRecord
from app.main import app
from app.services.deployment_history import (
    list_deployment_decisions,
    record_deployment_decision,
)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register_use_case(client):
    response = client.post(
        "/use-cases",
        json={
            "use_case_id": "deployment-history-test",
            "name": "Deployment History Test",
            "business_objective": "Test deployment decision history.",
            "risk_level": "medium",
            "evaluation_dataset": "customer_feedback_v1",
        },
    )

    assert response.status_code == 201


def run_async(coroutine):
    return asyncio.run(coroutine)


async def create_decision(
    session,
    candidate_id,
    decision="permitted",
):
    return await record_deployment_decision(
        session,
        use_case_id="deployment-history-test",
        candidate_id=candidate_id,
        release_approved=True,
        human_approval_granted=True,
        decision=decision,
        reasons=[] if decision == "permitted" else [
            "Deployment policy rejected the request."
        ],
        checks={
            "release_gate_approved": True,
            "human_approval": decision == "permitted",
        },
    )


def test_record_deployment_decision_persists_record(
    client,
    test_session_factory,
):
    register_use_case(client)

    async def execute():
        async with test_session_factory() as session:
            response = await create_decision(
                session,
                "candidate-v1",
            )

            record = await session.get(
                DeploymentRecord,
                response.deployment_id,
            )

            return response, record

    response, record = run_async(execute())

    assert record is not None
    assert response.deployment_id == record.deployment_id
    assert record.use_case_id == "deployment-history-test"
    assert record.candidate_id == "candidate-v1"
    assert record.release_approved is True
    assert record.human_approval_granted is True
    assert record.decision == "permitted"
    assert record.reasons == []
    assert record.checks["release_gate_approved"] is True
    assert record.created_at is not None


def test_list_deployment_decisions_supports_filtering_and_pagination(
    client,
    test_session_factory,
):
    register_use_case(client)

    async def execute():
        async with test_session_factory() as session:
            await create_decision(session, "candidate-v1")
            await create_decision(session, "candidate-v2")
            await create_decision(
                session,
                "candidate-v1",
                decision="blocked",
            )

            all_records = await list_deployment_decisions(
                session,
                "deployment-history-test",
                limit=10,
                offset=0,
            )

            filtered_records = await list_deployment_decisions(
                session,
                "deployment-history-test",
                candidate_id="candidate-v1",
                limit=10,
                offset=0,
            )

            paginated_records = await list_deployment_decisions(
                session,
                "deployment-history-test",
                limit=1,
                offset=1,
            )

            return (
                all_records,
                filtered_records,
                paginated_records,
            )

    all_records, filtered_records, paginated_records = run_async(
        execute()
    )

    assert len(all_records) == 3
    assert len(filtered_records) == 2
    assert all(
        record.candidate_id == "candidate-v1"
        for record in filtered_records
    )

    assert len(paginated_records) == 1


def test_list_deployment_decisions_returns_empty_for_unknown_use_case(
    test_session_factory,
):
    async def execute():
        async with test_session_factory() as session:
            return await list_deployment_decisions(
                session,
                "unknown-use-case",
            )

    records = run_async(execute())

    assert records == []