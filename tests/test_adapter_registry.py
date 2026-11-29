
import pytest

from app.integrations.base import ApplicationAdapter
from app.integrations.registry import (
    AdapterAlreadyRegisteredError,
    AdapterNotFoundError,
    AdapterRegistry,
)
from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)
from app.integrations.registry import adapter_registry


def test_shared_adapter_registry_is_available():
    assert adapter_registry is not None
    assert adapter_registry.list_registered_types() == []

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
        )

    async def health_check(self) -> ApplicationHealthResponse:
        from datetime import datetime, timezone

        return ApplicationHealthResponse(
            status="healthy",
            checked_at=datetime.now(timezone.utc),
        )


def test_register_and_resolve_adapter():
    registry = AdapterRegistry()
    registry.register("rest_api", MockAdapter)

    adapter = registry.resolve("rest_api")

    assert isinstance(adapter, MockAdapter)


def test_integration_type_is_normalized():
    registry = AdapterRegistry()
    registry.register(" REST_API ", MockAdapter)

    assert registry.supports("rest_api")
    assert registry.supports("REST_API")


def test_duplicate_registration_is_rejected():
    registry = AdapterRegistry()
    registry.register("rest_api", MockAdapter)

    with pytest.raises(AdapterAlreadyRegisteredError):
        registry.register("REST_API", MockAdapter)


def test_unknown_integration_type_raises_error():
    registry = AdapterRegistry()

    with pytest.raises(AdapterNotFoundError):
        registry.resolve("rest_api")


def test_supports_returns_false_for_unknown_type():
    registry = AdapterRegistry()

    assert registry.supports("rest_api") is False


def test_registered_types_are_sorted():
    registry = AdapterRegistry()
    registry.register("webhook", MockAdapter)
    registry.register("rest_api", MockAdapter)

    assert registry.list_registered_types() == [
        "rest_api",
        "webhook",
    ]


def test_empty_integration_type_is_rejected():
    registry = AdapterRegistry()

    with pytest.raises(ValueError):
        registry.register(" ", MockAdapter)


def test_factory_must_return_application_adapter():
    registry = AdapterRegistry()
    registry.register("invalid", lambda: object())

    with pytest.raises(TypeError, match="ApplicationAdapter"):
        registry.resolve("invalid")
