
from abc import ABC, abstractmethod

from app.models.integration import (
    ApplicationExecutionRequest,
    ApplicationExecutionResponse,
    ApplicationHealthResponse,
)


class ApplicationAdapter(ABC):
    """
    Base interface for integrating external AI applications.

    Concrete adapters translate the platform's canonical contract
    into the application's native API or execution mechanism.
    """

    @abstractmethod
    async def execute(
        self,
        request: ApplicationExecutionRequest,
    ) -> ApplicationExecutionResponse:
        """Execute a request against the integrated application."""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> ApplicationHealthResponse:
        """Check the integrated application's health."""
        raise NotImplementedError
