"""Application definition and reference data shared by the Catalogs integration and end-to-end
suites (the equivalent of `CatalogsTestShared` plus the .NET integration base classes' hooks)."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from catalogs.app import create_app
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_CLIENT_ID
from catalogs_testkit.fakers import BrandFaker, CategoryFaker, SupplierFaker
from platform_testing.auth import FakeJwtIssuer
from platform_testing.shared_fixture import ApplicationDefinition, SharedFixture

TEST_ENVIRONMENT: dict[str, str] = {
    "APP_ENVIRONMENT": "Test",
    "TELEMETRY_ENVIRONMENT": "Test",
    "CATALOGS_MIGRATE_ON_STARTUP": "true",
    "HEALTH_PRIVATE_MEMORY_LIMIT_MEGABYTES": "4096",
    "HEALTH_EXPIRE_AFTER_SECONDS": "0",
    "HEALTH_CPU_UNHEALTHY_PERCENTAGE": "100",
    "HEALTH_MEMORY_UNHEALTHY_PERCENTAGE": "100",
}


async def seed_references(shared: SharedFixture) -> None:
    """Inserts the brand, category and supplier that product tests refer to.

    Runs after every container reset, so plain inserts are enough.
    """
    sessions = await shared.factory.container.get(async_sessionmaker[AsyncSession])
    async with sessions.begin() as session:
        session.add_all(
            [
                BrandFaker(seed=1).generate(),
                CategoryFaker(seed=1).generate(),
                SupplierFaker(seed=1).generate(),
            ]
        )


def catalogs_application_definition() -> ApplicationDefinition:
    """Runs Catalogs against Postgres, RabbitMQ and Redis containers in the Test environment."""
    issuer = FakeJwtIssuer()
    issuer.options = issuer.options.model_copy(
        update={"audience": CATALOGS_CLIENT_ID, "client_id": CATALOGS_CLIENT_ID}
    )
    return ApplicationDefinition(
        create_app=create_app,
        containers=("postgres", "rabbitmq", "redis"),
        environment=dict(TEST_ENVIRONMENT),
        seeders=(seed_references,),
        jwt_issuer=issuer,
    )
