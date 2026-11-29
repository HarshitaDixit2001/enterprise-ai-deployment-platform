
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.integrations.base import ApplicationAdapter
from app.integrations.registry import AdapterRegistry
from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)
from app.services import integration_service


class HealthCheckAdapter(ApplicationAdapter):
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        return ApplicationExecutionResponse(
            request_id=request.request_id,
            status="succeeded",
            output={"result": "ok"},
            latency_ms=5,
        )

    async def health_check(self) -> ApplicationHealthResponse:
        return ApplicationHealthResponse(
            status="healthy",
            application_version="1.0.0",
            checked_at=datetime.now(timezone.utc),
            details={"service": "available"},
        )


def configure_application(monkeypatch, status):
    registry = AdapterRegistry()
    registry.register("rest_api", HealthCheckAdapter)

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
                status=status,
            )
        ),
    )


@pytest.mark.parametrize("status", ["active", "registered", "inactive"])
def test_check_application_health_for_any_registered_status(
    monkeypatch,
    status,
):
    configure_application(monkeypatch, status)

    result = asyncio.run(
        integration_service.check_application_health(
            session=object(),
            application_id="accounting-copilot",
        )
    )

    assert result.status == "healthy"
    assert result.application_version == "1.0.0"
    assert result.details["service"] == "available"


def test_check_application_health_for_missing_application(monkeypatch):
    from app.services.application_registry import (
        ApplicationNotFoundError,
    )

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
            integration_service.check_application_health(
                session=object(),
                application_id="missing-app",
            )
        )
