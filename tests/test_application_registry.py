
import pytest
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.db.database import Base
from app.models.application import ApplicationCreate, ApplicationUpdate
from app.services.application_registry import (
    ApplicationAlreadyExistsError,
    ApplicationNotFoundError,
    get_application,
    list_applications,
    register_application,
    update_application,
)
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from app.db.models import Application, UseCaseRecord
from sqlalchemy import event
@pytest.fixture
def anyio_backend():
    return "asyncio"

@pytest.fixture
async def db_session(anyio_backend):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    @event.listens_for(engine.sync_engine, "connect")
    def enable_sqlite_foreign_keys(
        dbapi_connection,
        connection_record,
    ):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with session_factory() as session:
        yield session

    await engine.dispose()

def valid_application() -> ApplicationCreate:
    return ApplicationCreate(
        application_id="accounting-copilot",
        name="AI Accounting Copilot",
        description="Accounting knowledge and transaction assistance.",
        application_version="1.0.0",
        contract_version="1.0",
        integration_type="rest_api",
        capabilities=["rag", "transaction_explanation"],
        metadata={"environment": "development"},
    )


@pytest.mark.anyio
async def test_register_application(db_session):
    application = await register_application(
        db_session,
        valid_application(),
    )

    assert application.application_id == "accounting-copilot"
    assert application.name == "AI Accounting Copilot"
    assert application.capabilities == ["rag", "transaction_explanation"]


@pytest.mark.anyio
async def test_duplicate_application_is_rejected(db_session):
    payload = valid_application()

    await register_application(db_session, payload)

    with pytest.raises(ApplicationAlreadyExistsError):
        await register_application(db_session, payload)


@pytest.mark.anyio
async def test_get_application(db_session):
    await register_application(db_session, valid_application())

    application = await get_application(
        db_session,
        "accounting-copilot",
    )

    assert application.application_id == "accounting-copilot"


@pytest.mark.anyio
async def test_missing_application_raises_error(db_session):
    with pytest.raises(ApplicationNotFoundError):
        await get_application(db_session, "missing-application")


@pytest.mark.anyio
async def test_list_applications(db_session):
    await register_application(db_session, valid_application())

    applications = await list_applications(db_session)

    assert len(applications) == 1
    assert applications[0].application_id == "accounting-copilot"


@pytest.mark.anyio
async def test_update_application_changes_only_provided_fields(db_session):
    await register_application(db_session, valid_application())

    updated = await update_application(
        db_session,
        "accounting-copilot",
        ApplicationUpdate(
            name="Updated Accounting Copilot",
            status="active",
        ),
    )

    assert updated.name == "Updated Accounting Copilot"
    assert updated.status == "active"
    assert updated.description == (
        "Accounting knowledge and transaction assistance."
    )
    assert updated.capabilities == ["rag", "transaction_explanation"]


@pytest.mark.anyio
async def test_update_missing_application_raises_error(db_session):
    with pytest.raises(ApplicationNotFoundError):
        await update_application(
            db_session,
            "missing-application",
            ApplicationUpdate(status="active"),
        )

@pytest.mark.anyio
async def test_application_cannot_be_deleted_while_use_cases_reference_it(
    db_session,
):
    application = Application(
        application_id="accounting-copilot",
        name="AI Accounting Copilot",
        description="Accounting AI application",
        application_version="1.0.0",
        contract_version="1.0",
        integration_type="rest_api",
        capabilities=["rag"],
        status="registered",
        application_metadata={},
    )

    db_session.add(application)
    await db_session.commit()

    use_case = UseCaseRecord(
        use_case_id="accounting-qa",
        application_id="accounting-copilot",
        name="Accounting Q&A",
        business_objective="Answer accounting questions.",
        risk_level="medium",
        evaluation_dataset="accounting_v1",
        criteria={},
        requires_human_approval=True,
    )

    db_session.add(use_case)
    await db_session.commit()

    await db_session.delete(application)

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()