"""Messaging, caching, validation and mediator pipeline registration."""

from collections.abc import Iterable
from urllib.parse import urlsplit

from platform_caching import (
    CacheOptions,
    CachingBehavior,
    CachingProvider,
    InvalidateCachingBehavior,
)
from platform_core.behaviors import DiagnosticsBehavior, LoggingBehavior
from platform_core.di import CoreProvider
from platform_core.event_bus import EventHandlerRegistry
from platform_core.mediator import register_behaviors
from platform_health_check import CallableCheck, HealthCheckService, TcpConnectCheck
from platform_messaging import MessagingProvider, RabbitMqOptions
from platform_persistence_postgres import TransactionBehavior
from platform_validation import RequestValidationBehavior, ValidationProvider, Validator
from platform_web import ApplicationBuilder


def register_pipeline_behaviors() -> None:
    # Caching behaviors apply to every request and run outside the transaction behavior, so
    # invalidation happens after the write commits rather than before it.
    register_behaviors(
        LoggingBehavior,
        DiagnosticsBehavior,
        RequestValidationBehavior,
        CachingBehavior,
        InvalidateCachingBehavior,
        TransactionBehavior,
    )


def add_infrastructure(  # noqa: PLR0913 - each provider needs its own explicit option
    builder: ApplicationBuilder,
    *,
    event_handlers: EventHandlerRegistry,
    worker_id: int,
    rabbit: RabbitMqOptions,
    cache: CacheOptions,
    validators: Iterable[type[Validator]] = (),
    consumes: Iterable[type] = (),
) -> None:
    # Behaviors are process-wide, so they are registered before the providers that use them.
    register_pipeline_behaviors()
    builder.add_providers(
        CoreProvider(registry=event_handlers, worker_id=worker_id),
        MessagingProvider(rabbit_options=rabbit, consumes=tuple(consumes)),
        CachingProvider(cache),
        ValidationProvider(*validators),
    )


def register_infrastructure_health(
    health: HealthCheckService, *, rabbit: RabbitMqOptions, cache: CacheOptions
) -> None:
    async def missing_redis() -> bool:
        return False

    rabbit_url = urlsplit(rabbit.amqp_url())
    if rabbit_url.hostname is not None:
        health.register(TcpConnectCheck(rabbit_url.hostname, rabbit_url.port or 5672, tags=()))
    if cache.redis.connection_url is None:
        health.register(CallableCheck("redis", missing_redis))
        return
    redis_url = urlsplit(cache.redis.connection_url.get_secret_value())
    if redis_url.hostname is None:
        health.register(CallableCheck("redis", missing_redis))
    else:
        health.register(TcpConnectCheck(redis_url.hostname, redis_url.port or 6379, tags=()))
