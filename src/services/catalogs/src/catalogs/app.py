"""Catalogs application factory and infrastructure lifecycle."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from catalogs.application_configuration import add_application_services, map_application_endpoints
from catalogs.products.configuration import PRODUCT_VALIDATORS
from catalogs.settings import CatalogsSettings
from catalogs.shared.extensions.host_application_builder.authentication import (
    add_custom_authentication,
)
from catalogs.shared.extensions.host_application_builder.infrastructure import (
    add_infrastructure,
    register_infrastructure_health,
)
from catalogs.shared.extensions.host_application_builder.storage import (
    add_storage,
    migrate_database,
    register_storage_health,
)
from catalogs.shared.extensions.web_application.correlation import CorrelationIdMiddleware
from catalogs.shared.extensions.web_application.infrastructure import use_infrastructure
from catalogs.shared.extensions.web_application.telemetry import (
    shutdown_telemetry,
    telemetry_options,
    use_telemetry,
)
from catalogs.suppliers.configuration import SUPPLIER_EVENTS
from platform_caching import CacheOptions
from platform_core.event_bus import EventHandlerRegistry
from platform_health_check import HealthCheckOptions, create_default_service
from platform_messaging import MessagingHost, RabbitMqOptions
from platform_web import ApplicationBuilder


def create_app() -> FastAPI:
    settings = CatalogsSettings()
    postgres = settings.postgres_options()
    rabbit = RabbitMqOptions()
    cache = CacheOptions()
    health_options = HealthCheckOptions()
    health = create_default_service(health_options)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        try:
            if settings.migrate_on_startup:
                await migrate_database(container, postgres)
            host = await container.get(MessagingHost)
            async with host:
                yield
        finally:
            await container.close()
            shutdown_telemetry(app, telemetry)

    app = FastAPI(title="Catalogs", version="1.0.0", lifespan=lifespan)
    telemetry = use_telemetry(app, telemetry_options())
    add_custom_authentication(app)
    builder = ApplicationBuilder(app)
    event_handlers = EventHandlerRegistry()
    add_infrastructure(
        builder,
        event_handlers=event_handlers,
        worker_id=settings.worker_id,
        rabbit=rabbit,
        cache=cache,
        validators=PRODUCT_VALIDATORS,
        consumes=SUPPLIER_EVENTS,
    )
    add_storage(builder, postgres)
    add_application_services(builder, event_handlers)
    container = builder.build_container()
    register_storage_health(health, container)
    register_infrastructure_health(health, rabbit=rabbit, cache=cache)
    use_infrastructure(
        app, environment=settings.environment, health=health, health_options=health_options
    )
    map_application_endpoints(app)
    # Added last so it wraps every other layer, including error responses.
    app.add_middleware(CorrelationIdMiddleware)
    return app
