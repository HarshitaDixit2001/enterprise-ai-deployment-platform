
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.integrations.base import ApplicationAdapter
from app.integrations.registry import (
    AdapterNotFoundError,
    AdapterRegistry,
)
from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)
from app.services import integration_service
from app.services.application_registry import ApplicationNotFoundError
from app.services.integration_service import (
    ApplicationNotActiveError,
    ApplicationResponseMismatchError,
    UseCaseApplicationMismatchError,
)
from app.services.use_case_registry import UseCaseNotFoundError


class MockAdapter(ApplicationAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        return ApplicationExecutionResponse(
            request_id=request.request_id,
            status="succeeded",
            output={"result": "mock"},
            latency_ms=10,
            input_tokens=20,
            output_tokens=30,
            cost=0.001,
        )

    async def health_check(self) -> ApplicationHealthResponse:
        return ApplicationHealthResponse(
            status="healthy",
            checked_at=datetime.now(timezone.utc),
        )


class MismatchedResponseAdapter(MockAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        return ApplicationExecutionResponse(
            request_id="different-request-id",
            status="succeeded",
            output={"result": "mock"},
            latency_ms=10,
        )


class FailedResponseAdapter(MockAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        return ApplicationExecutionResponse(
            request_id=request.request_id,
            status="failed",
            error_code="UPSTREAM_ERROR",
            error_message="The application could not process the request.",
            latency_ms=25,
        )


class ExceptionAdapter(MockAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        raise RuntimeError("Simulated adapter failure")


def create_request():
    return ApplicationExecutionRequest(
        request_id="request-123",
        use_case_id="accounting-query",
        input={"question": "Explain this transaction"},
    )


def create_session():
    session = SimpleNamespace(
        add=Mock(),
        commit=AsyncMock(),
    )
    return session


def configure_active_application(monkeypatch, adapter_class):
    registry = AdapterRegistry()
    registry.register("rest_api", adapter_class)

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        registry,
    )
    monkeypatch.setattr(
        integration_service,
        "get_application",
        AsyncMock(
            return_value=SimpleNamespace(
                integration_type="rest_api",
                status="active",
            )
        ),
    )
    monkeypatch.setattr(
        integration_service,
        "get_use_case",
        AsyncMock(
            return_value=SimpleNamespace(
                use_case_id="accounting-query",
                application_id="accounting-copilot",
            )
        ),
    )


def test_resolve_application_adapter(monkeypatch):
    configure_active_application(monkeypatch, MockAdapter)

    adapter = asyncio.run(
        integration_service.resolve_application_adapter(
            session=object(),
            application_id="accounting-copilot",
        )
    )

    assert isinstance(adapter, MockAdapter)


def test_resolve_adapter_for_missing_application(monkeypatch):
    monkeypatch.setattr(
        integration_service,
        "get_application",
        AsyncMock(
            side_effect=ApplicationNotFoundError(
                "Application was not found."
            )
        ),
    )

    with pytest.raises(ApplicationNotFoundError):
        asyncio.run(
            integration_service.resolve_application_adapter(
                session=object(),
                application_id="missing-app",
            )
        )


def test_resolve_adapter_for_unsupported_integration_type(monkeypatch):
    registry = AdapterRegistry()

    monkeypatch.setattr(
        integration_service,
        "adapter_registry",
        registry,
    )
    monkeypatch.setattr(
        integration_service,
        "get_application",
        AsyncMock(
            return_value=SimpleNamespace(
                integration_type="unsupported_type",
                status="active",
            )
        ),
    )

    with pytest.raises(AdapterNotFoundError):
        asyncio.run(
            integration_service.resolve_application_adapter(
                session=object(),
                application_id="unknown-integration",
            )
        )


@pytest.mark.parametrize("status", ["registered", "inactive"])
def test_resolve_adapter_rejects_non_active_application(
    monkeypatch,
    status,
):
    configure_active_application(monkeypatch, MockAdapter)

    integration_service.get_application.return_value.status = status

    with pytest.raises(ApplicationNotActiveError):
        asyncio.run(
            integration_service.resolve_application_adapter(
                session=object(),
                application_id="accounting-copilot",
            )
        )


def test_execute_application_request_persists_success(monkeypatch):
    configure_active_application(monkeypatch, MockAdapter)

    request = create_request()
    session = create_session()

    response = asyncio.run(
        integration_service.execute_application_request(
            session=session,
            application_id="accounting-copilot",
            request=request,
        )
    )

    assert response.request_id == request.request_id
    assert response.status == "succeeded"
    assert response.output == {"result": "mock"}

    session.add.assert_called_once()
    session.commit.assert_awaited_once()

    record = session.add.call_args.args[0]

    assert record.request_id == request.request_id
    assert record.application_id == "accounting-copilot"
    assert record.use_case_id == "accounting-query"
    assert record.status == "succeeded"
    assert record.latency_ms == 10
    assert record.input_tokens == 20
    assert record.output_tokens == 30
    assert record.cost == 0.001
    assert record.completed_at is not None


def test_execute_application_request_persists_adapter_failure(
    monkeypatch,
):
    configure_active_application(monkeypatch, FailedResponseAdapter)

    request = create_request()
    session = create_session()

    response = asyncio.run(
        integration_service.execute_application_request(
            session=session,
            application_id="accounting-copilot",
            request=request,
        )
    )

    assert response.status == "failed"

    session.add.assert_called_once()
    session.commit.assert_awaited_once()

    record = session.add.call_args.args[0]

    assert record.status == "failed"
    assert record.error_code == "UPSTREAM_ERROR"
    assert record.error_message == (
        "The application could not process the request."
    )
    assert record.latency_ms == 25


def test_execute_application_request_persists_unexpected_exception(
    monkeypatch,
):
    configure_active_application(monkeypatch, ExceptionAdapter)

    request = create_request()
    session = create_session()

    with pytest.raises(
        RuntimeError,
        match="Simulated adapter failure",
    ):
        asyncio.run(
            integration_service.execute_application_request(
                session=session,
                application_id="accounting-copilot",
                request=request,
            )
        )

    session.add.assert_called_once()
    session.commit.assert_awaited_once()

    record = session.add.call_args.args[0]

    assert record.status == "failed"
    assert record.error_code == "RuntimeError"
    assert record.error_message == "Application adapter execution failed."
    assert record.completed_at is not None


def test_execute_application_request_rejects_missing_use_case(
    monkeypatch,
):
    configure_active_application(monkeypatch, MockAdapter)

    integration_service.get_use_case.side_effect = UseCaseNotFoundError(
        "Use case was not found."
    )

    adapter = integration_service.adapter_registry.resolve("rest_api")
    execute_mock = AsyncMock(wraps=adapter.execute)
    adapter.execute = execute_mock

    session = create_session()

    with pytest.raises(UseCaseNotFoundError):
        asyncio.run(
            integration_service.execute_application_request(
                session=session,
                application_id="accounting-copilot",
                request=create_request(),
            )
        )

    execute_mock.assert_not_awaited()
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_execute_application_request_rejects_another_applications_use_case(
    monkeypatch,
):
    configure_active_application(monkeypatch, MockAdapter)

    integration_service.get_use_case.return_value.application_id = (
        "debugging-copilot"
    )

    adapter = integration_service.adapter_registry.resolve("rest_api")
    execute_mock = AsyncMock(wraps=adapter.execute)
    adapter.execute = execute_mock

    session = create_session()

    with pytest.raises(UseCaseApplicationMismatchError):
        asyncio.run(
            integration_service.execute_application_request(
                session=session,
                application_id="accounting-copilot",
                request=create_request(),
            )
        )

    execute_mock.assert_not_awaited()
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_execute_application_request_rejects_unassociated_use_case(
    monkeypatch,
):
    configure_active_application(monkeypatch, MockAdapter)

    integration_service.get_use_case.return_value.application_id = None

    adapter = integration_service.adapter_registry.resolve("rest_api")
    execute_mock = AsyncMock(wraps=adapter.execute)
    adapter.execute = execute_mock

    session = create_session()

    with pytest.raises(UseCaseApplicationMismatchError):
        asyncio.run(
            integration_service.execute_application_request(
                session=session,
                application_id="accounting-copilot",
                request=create_request(),
            )
        )

    execute_mock.assert_not_awaited()
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


def test_execute_application_request_persists_mismatched_request_id(
    monkeypatch,
):
    configure_active_application(
        monkeypatch,
        MismatchedResponseAdapter,
    )

    request = create_request()
    session = create_session()

    with pytest.raises(ApplicationResponseMismatchError):
        asyncio.run(
            integration_service.execute_application_request(
                session=session,
                application_id="accounting-copilot",
                request=request,
            )
        )

    session.add.assert_called_once()
    session.commit.assert_awaited_once()

    record = session.add.call_args.args[0]

    assert record.status == "failed"
    assert record.error_code == "ApplicationResponseMismatchError"
    assert record.request_id == request.request_id
