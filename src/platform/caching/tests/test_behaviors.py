from dataclasses import dataclass

import pytest

from platform_abstractions.caching import CacheRequest, InvalidateCacheRequest
from platform_abstractions.commands import Command
from platform_abstractions.queries import Query
from platform_caching import CachingBehavior, HybridCacheService, InvalidateCachingBehavior
from platform_core.mediator import ScopedMediator, register_behaviors, register_handlers
from platform_core.resolver import FactoryResolver


@dataclass
class Product:
    id: int
    name: str


class Backend:
    reads = 0
    writes = 0


@dataclass
class GetProduct(Query[Product], CacheRequest):
    product_id: int

    @property
    def cache_key(self) -> str:
        return f"ch_product-{self.product_id}"

    @property
    def tags(self) -> frozenset[str]:
        return frozenset({"products"})


class GetProductHandler:
    async def handle(self, request: GetProduct) -> Product:
        Backend.reads += 1
        return Product(id=request.product_id, name=f"v{Backend.reads}")


@dataclass
class RenameProduct(Command[None], InvalidateCacheRequest):
    product_id: int
    fail: bool = False

    @property
    def cache_keys(self) -> list[str]:
        return [f"ch_product-{self.product_id}"]


class RenameProductHandler:
    async def handle(self, request: RenameProduct) -> None:
        Backend.writes += 1
        if request.fail:
            raise RuntimeError


@dataclass
class InvalidateAll(Command[None], InvalidateCacheRequest):
    @property
    def cache_keys(self) -> list[str]:
        return []

    @property
    def cache_tags(self) -> list[str]:
        return ["products"]


class InvalidateAllHandler:
    async def handle(self, request: InvalidateAll) -> None: ...


@dataclass
class Untyped(Query, CacheRequest):
    @property
    def cache_key(self) -> str:
        return "untyped"


class UntypedHandler:
    calls = 0

    async def handle(self, request: Untyped) -> str:
        UntypedHandler.calls += 1
        return "x"


@dataclass
class Plain(Query[str]):
    value: str


class PlainHandler:
    async def handle(self, request: Plain) -> str:
        return request.value


@pytest.fixture
def mediator(cache: HybridCacheService) -> ScopedMediator:
    Backend.reads = Backend.writes = 0
    UntypedHandler.calls = 0
    register_handlers(
        GetProductHandler, RenameProductHandler, InvalidateAllHandler, UntypedHandler, PlainHandler
    )
    register_behaviors(CachingBehavior, InvalidateCachingBehavior)
    return ScopedMediator(
        FactoryResolver(
            {
                CachingBehavior: lambda: CachingBehavior(cache),
                InvalidateCachingBehavior: lambda: InvalidateCachingBehavior(cache),
            }
        )
    )


async def should_serve_second_call_from_cache_when_request_is_cacheable(
    mediator: ScopedMediator,
) -> None:
    first = await mediator.send(GetProduct(product_id=1))
    second = await mediator.send(GetProduct(product_id=1))

    assert first == second == Product(id=1, name="v1")
    assert Backend.reads == 1


async def should_cache_per_key_when_requests_differ(mediator: ScopedMediator) -> None:
    await mediator.send(GetProduct(product_id=1))
    await mediator.send(GetProduct(product_id=2))

    assert Backend.reads == 2


async def should_evict_key_after_handler_when_invalidating(mediator: ScopedMediator) -> None:
    await mediator.send(GetProduct(product_id=1))

    await mediator.send(RenameProduct(product_id=1))
    refreshed = await mediator.send(GetProduct(product_id=1))

    assert refreshed.name == "v2"


async def should_keep_cache_when_invalidating_handler_fails(mediator: ScopedMediator) -> None:
    await mediator.send(GetProduct(product_id=1))

    with pytest.raises(RuntimeError):
        await mediator.send(RenameProduct(product_id=1, fail=True))

    assert (await mediator.send(GetProduct(product_id=1))).name == "v1"


async def should_evict_by_tag_when_request_declares_tags(mediator: ScopedMediator) -> None:
    await mediator.send(GetProduct(product_id=1))
    await mediator.send(GetProduct(product_id=2))

    await mediator.send(InvalidateAll())
    await mediator.send(GetProduct(product_id=1))

    assert Backend.reads == 3


async def should_skip_caching_when_response_type_is_unknown(mediator: ScopedMediator) -> None:
    await mediator.send(Untyped())
    await mediator.send(Untyped())

    assert UntypedHandler.calls == 2


async def should_pass_through_when_request_is_not_cache_aware(mediator: ScopedMediator) -> None:
    assert await mediator.send(Plain(value="x")) == "x"
