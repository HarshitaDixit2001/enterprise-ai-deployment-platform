
import pytest

from app.integrations.base import ApplicationAdapter


class MissingExecuteAdapter(ApplicationAdapter):
    async def health_check(self):
        pass


class MissingHealthAdapter(ApplicationAdapter):
    async def execute(self, request):
        pass


class CompleteAdapter(ApplicationAdapter):
    async def execute(self, request):
        pass

    async def health_check(self):
        pass


def test_adapter_requires_execute_implementation():
    with pytest.raises(TypeError, match="execute"):
        MissingExecuteAdapter()


def test_adapter_requires_health_check_implementation():
    with pytest.raises(TypeError, match="health_check"):
        MissingHealthAdapter()


def test_complete_adapter_can_be_instantiated():
    adapter = CompleteAdapter()

    assert isinstance(adapter, ApplicationAdapter)
    assert callable(adapter.execute)
    assert callable(adapter.health_check)
