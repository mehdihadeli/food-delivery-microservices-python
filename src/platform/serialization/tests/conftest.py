import pytest

from platform_serialization import JsonSerializer, MessagePackSerializer, PrimitiveSerializer


@pytest.fixture(params=[JsonSerializer, MessagePackSerializer], ids=["json", "msgpack"])
def serializer(request: pytest.FixtureRequest) -> PrimitiveSerializer:
    return request.param()
