
from collections.abc import Callable

from app.integrations.base import ApplicationAdapter


AdapterFactory = Callable[[], ApplicationAdapter]


class AdapterAlreadyRegisteredError(Exception):
    """Raised when an integration type is already registered."""


class AdapterNotFoundError(Exception):
    """Raised when no adapter exists for an integration type."""


class AdapterRegistry:
    """
    Maps application integration types to adapter factories.

    Factories allow adapters to receive dependencies later without
    coupling the registry to their constructors.
    """

    def __init__(self) -> None:
        self._factories: dict[str, AdapterFactory] = {}

    @staticmethod
    def _normalize_integration_type(integration_type: str) -> str:
        normalized = integration_type.strip().lower()

        if not normalized:
            raise ValueError("Integration type cannot be empty.")

        return normalized

    def register(
        self,
        integration_type: str,
        factory: AdapterFactory,
    ) -> None:
        """Register a factory for an integration type."""

        key = self._normalize_integration_type(integration_type)

        if key in self._factories:
            raise AdapterAlreadyRegisteredError(
                f"An adapter for '{key}' is already registered."
            )

        if not callable(factory):
            raise TypeError("Adapter factory must be callable.")

        self._factories[key] = factory

    def resolve(self, integration_type: str) -> ApplicationAdapter:
        """Create and return an adapter for the requested integration type."""

        key = self._normalize_integration_type(integration_type)

        factory = self._factories.get(key)

        if factory is None:
            raise AdapterNotFoundError(
                f"No adapter is registered for '{key}'."
            )

        adapter = factory()

        if not isinstance(adapter, ApplicationAdapter):
            raise TypeError(
                f"The factory registered for '{key}' "
                "did not return an ApplicationAdapter."
            )

        return adapter

    def supports(self, integration_type: str) -> bool:
        """Check whether an integration type has a registered adapter."""

        key = self._normalize_integration_type(integration_type)
        return key in self._factories

    def list_registered_types(self) -> list[str]:
        """Return registered integration types."""

        return sorted(self._factories)
adapter_registry = AdapterRegistry()