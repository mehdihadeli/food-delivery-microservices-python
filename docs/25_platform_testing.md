# Platform testing

`src/platform/testing/` (`platform-testing`, module `platform_testing`) is the shared test infrastructure for services, BFFs and platform packages. It ports the .NET `Tests.Shared` project: Testcontainers fixtures, a fake identity provider, a fake HTTP server, an application factory, and assertion, mocking and data-generation helpers. It ships a pytest plugin (`pytest11` entry point), so installing the package is enough; no `pytest_plugins` line is needed.

## Tool mapping from .NET

| Concern              | .NET                                                | Python                                                                 | Notes                                                                                         |
| -------------------- | --------------------------------------------------- | ---------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| Test framework       | xUnit, `IAsyncLifetime`                             | `pytest`, `pytest-asyncio`                                             | Fixtures replace collection and class fixtures; scope `session` replaces a shared collection. |
| Containers           | Testcontainers for .NET                             | `testcontainers` (`testcontainers.community.*` modules)                | PostgreSQL, MongoDB, RabbitMQ, Redis. Started in parallel, reset between tests.               |
| Mocking              | NSubstitute                                         | `unittest.mock.create_autospec` via `substitute_for`                   | Strict: unknown attributes and wrong signatures fail. `assert_received` mirrors `Received()`. |
| Assertions           | Shouldly, FluentAssertions                          | plain `assert`, `dirty-equals`, `assert_response`, `assert_equivalent` | `IsStr`, `IsUUID`, `IsPartialDict` and friends replace `BeEquivalentTo` wildcards.            |
| Fake data            | Bogus, AutoBogus                                    | `faker`, `polyfactory`                                                 | `fake`, `data`, `fake_many`, `seed_fakes` wrap Faker; polyfactory builds models.              |
| Fake HTTP service    | WireMock.Net                                        | `pytest-httpserver`                                                    | `FakeHttpServer` adds request logging and `reset()`.                                          |
| In-process app host  | `WebApplicationFactory`                             | `httpx.ASGITransport` + `asgi-lifespan`                                | `ApplicationFactory` runs lifespan, overrides settings through environment variables.         |
| Real-socket app host | `WebApplicationFactoryWithHost`, Kestrel            | `uvicorn` on a free loopback port                                      | `LiveServer` serves the running app over HTTP for end-to-end tests.                           |
| Test base classes    | `IntegrationTest`, `EndToEndTest`                   | `integration_test`, `live_server` fixtures                             | Seed before, reset after; env overrides live in `ApplicationDefinition.environment`.          |
| Async waiting        | `WaitUntil`, test harness                           | `wait_until`, `Observer`                                               | Polls with a timeout; raises `AssertionError` with the last observation.                      |
| DbContext helpers    | `ExecuteEfDbContextAsync`, `InsertEfDbContextAsync` | `SharedFixture.execute_db`, `insert_db`, `find_db`                     | Sessions come from the app's container; the rollback variant leaves no state.                 |
| Message tracking     | `ShouldPublishing`, tracked session                 | `MessageSpy` via `SharedFixture.spy_on`                                | Binds a private queue to the type's exchange and waits for matching payloads.                 |
| Fake auth            | custom test auth handler                            | `FakeJwtIssuer`                                                        | Signs RS256 tokens; JWKS is served from the fake HTTP server, so real token validation runs.  |

## Defining a service's fixtures

Each service defines one session fixture; everything else comes from the plugin.

```python
# tests/conftest.py
import pytest

from catalogs.app import create_app
from platform_testing import ApplicationDefinition


@pytest.fixture(scope="session")
def application_definition() -> ApplicationDefinition:
    return ApplicationDefinition(
        create_app=create_app,
        containers=("postgres", "rabbitmq"),
    )
```

Only the containers named in `containers` start. Their connection settings are exported as environment variables (`POSTGRES_CONNECTION_STRING`, `MONGO_CONNECTION_STRING`, `MONGO_DATABASE_NAME`, `RABBITMQ_CONNECTION_STRING`, `CACHE_REDIS__CONNECTION_URL`) before `create_app` runs, so the app reads them through its normal `pydantic-settings` classes. Keycloak settings point at the fake identity provider unless `use_fake_auth=False`.

```python
# tests/integration/test_items.py
import httpx

from platform_testing import IsUUID, assert_response


async def should_create_item_when_user_is_admin(admin_client: httpx.AsyncClient) -> None:
    response = await admin_client.post("/items", json={"name": "pizza"})

    assert_response(response).has_status(201).has_json({"id": IsUUID, "name": "pizza"})
```

## Fixtures

| Fixture                                                                          | Scope    | Purpose                                                                        |
| -------------------------------------------------------------------------------- | -------- | ------------------------------------------------------------------------------ |
| `application_definition`                                                         | session  | Defined by the service; describes the app and its infrastructure.              |
| `shared_fixture`                                                                 | session  | Starts containers, fake HTTP server, fake issuer and the app once.             |
| `integration_test`                                                               | function | Seeds before the test and resets containers and fake server afterwards.        |
| `guest_client`, `user_client`, `admin_client`                                    | function | `httpx.AsyncClient` against the app with no token, a normal or an admin token. |
| `live_server`                                                                    | function | `LiveServer`: the same running app on a real loopback socket.                  |
| `live_client`, `live_user_client`, `live_admin_client`                           | function | The same three identities, sent over the socket.                               |
| `fake_http_server`                                                               | function | A fresh fake HTTP server for tests that need no application.                   |
| `jwt_issuer`                                                                     | session  | A `FakeJwtIssuer` for token-only tests.                                        |
| `postgres_container`, `mongo_container`, `rabbitmq_container`, `redis_container` | session  | One container, for tests of infrastructure code without the full app.          |
| `keycloak_container`                                                             | session  | `KeycloakFixture` with the project realm imported; `login_as(username)`.       |
| `keycloak_realm_file`                                                            | session  | Path to the realm JSON. The plugin fails until a service overrides it.         |
| `testing_options`                                                                | session  | `TestingOptions` read from `TESTING_*` variables.                              |

## Database and broker helpers

`integration_test` exposes the same helpers the .NET `IntegrationTestBase` offers. The database helpers resolve `async_sessionmaker[AsyncSession]` from the application's container, so the app must register it.

```python
async def should_persist_brand_when_inserted(integration_test: SharedFixture) -> None:
    await integration_test.insert_db(brand)

    assert await integration_test.find_db(Brand, brand.id) is not None
```

- `execute_db(action)` runs `action(session)` in one transaction, committing on success and rolling back when it raises.
- `execute_db_and_roll_back(action)` always rolls back, for reads that must leave nothing behind.
- `insert_db(*entities)` and `find_db(model, key)` are the common single-purpose cases.

`spy_on(*message_types)` returns a `MessageSpy` for the `rabbitmq` container. Start it before the action under test, because its queue only sees messages published after it is bound:

```python
async with integration_test.spy_on(ProductCreatedV1) as spy:
    response = await admin_client.post("/api/v1/catalogs/products", json=payload)

message = await spy.should_receive(ProductCreatedV1, lambda body: body["name"] == "pizza")
```

`should_receive` raises `TimeoutError` when nothing matches; `should_not_receive` fails if a message of that type arrives within the window. The spy reads the broker, not the outbox table, because the relay deletes rows once it sends them.

## Categories and markers

Tests under a directory named `unit`, `integration` or `end_to_end` (or `end-to-end`) get the matching marker automatically. Other markers: `load_test`, `skip_ci`, `keycloak` (needs the Keycloak container with the project realm), `bug(id)`, `feature(id)`.

```bash
uv run pytest --no-cov -m unit
uv run pytest --no-cov -m "integration or end_to_end"
uv run pytest --no-cov -m "not integration and not end_to_end"
```

End-to-end tests use the same infrastructure as integration tests. They take the `live_*` fixtures, so every request travels through a real socket and the HTTP stack instead of the in-process ASGI transport. Both suites seed before and reset after each test through `integration_test`; use `integration_test` or `guest_client` for in-process tests and `live_client` for end-to-end ones.

To swap a dependency in a test run, name the container in `ApplicationDefinition.containers`; the fixture starts it and exports its connection string. Put other environment overrides in `ApplicationDefinition.environment`; they apply before the app is built, like the .NET `OverrideEnvKeyValues` hook. `configurators` tweak the created app (dependency overrides), like `SetupTestConfigureServices`.

## Settings

| Variable                  | Default                | Purpose                                                            |
| ------------------------- | ---------------------- | ------------------------------------------------------------------ |
| `TESTING_POSTGRES_IMAGE`  | `postgres:17-alpine`   | PostgreSQL image.                                                  |
| `TESTING_MONGO_IMAGE`     | `mongo:8`              | MongoDB image.                                                     |
| `TESTING_RABBITMQ_IMAGE`  | `rabbitmq:3.13-alpine` | RabbitMQ image.                                                    |
| `TESTING_REDIS_IMAGE`     | `redis:7-alpine`       | Redis image.                                                       |
| `TESTING_KEYCLOAK_IMAGE`  | `quay.io/keycloak/keycloak:26.4` | Keycloak image; starts with `start-dev --import-realm`.  |
| `TESTING_REQUIRE_DOCKER`  | `false`                | Fail instead of skipping when Docker is unavailable. Set it in CI. |
| `TESTING_TIMEOUT_SECONDS` | `180`                  | Default wait for asynchronous effects.                             |
| `TESTING_SEED`            | none                   | Seed for generated data; set it to reproduce a failing run.        |

## Keycloak and correlation helpers

`KeycloakFixture` starts Keycloak with the realm file imported. A service provides the file by overriding the session fixture `keycloak_realm_file` in its `conftest.py`; the plugin fails with a clear message until it does. The realm's `${...}` placeholders are filled with random per-run secrets, so no credential lives in source, and the fixture raises `ValueError` when a placeholder is missing.

```python
# tests/integration/conftest.py
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def keycloak_realm_file() -> Path:
    """The project realm export, resolved from the repository root."""
    repository_root = Path(__file__).resolve().parents[5]
    return (
        repository_root
        / "deployments"
        / "docker-compose"
        / "configs"
        / "food-delivery-microservices-realm.json"
    )
```

```python
# tests/integration/test_keycloak.py
import pytest

from platform_testing.containers import KeycloakFixture


@pytest.mark.keycloak
@pytest.mark.parametrize("username", ["app-admin", "app-user"])
async def should_issue_token_when_user_logs_in(keycloak_container: KeycloakFixture, username: str) -> None:
    token = await keycloak_container.login_as(username)

    assert token
```

`login_as` uses the OAuth password grant with the test client, so it returns a real token that the application validates against the realm's JWKS. `request_access_token` offers the same login without the fixture, for tests that point at an existing server.

The correlation helpers in `platform_testing.correlation` set the `X-Correlation-ID` header. `correlation_headers(correlation_id=None)` builds the header, generating an id when none is given. `bearer_headers(token, *, correlation_id=None)` adds the `Authorization` header to it.

`WorkerRunner` in `platform_testing.workers` runs background workers, such as a message consumer, alongside a test. `start(name, worker)` takes a factory (a callable that returns a coroutine), runs it as a named asyncio task, and raises `ValueError` when a worker with that name is already running. Leaving the `async with` block cancels the workers and re-raises the first worker failure, unless the block itself already raised. Inside the block, `raise_if_failed()` surfaces a crash early.

```python
import asyncio

from platform_testing.workers import WorkerRunner

async with WorkerRunner() as workers:
    workers.start("relay", relay_loop)
    await asyncio.sleep(0.01)
    workers.raise_if_failed()
```

## Catalogs testkit

`tests/catalogs-testkit` (`catalogs_testkit`) builds valid Catalogs aggregates for tests and holds the application definition shared by the Catalogs integration and end-to-end suites, the equivalent of `FoodDelivery.Services.Catalogs.TestShared`. Both suites' `conftest.py` return `catalogs_application_definition()` from `catalogs_testkit.application`, which starts Postgres, RabbitMQ and Redis, sets the Test environment and seeds the reference brand, category and supplier before every test. The fakers call the aggregate factory methods, so generated data always satisfies the domain rules. Each faker numbers its aggregates from 1, and `seed` makes the data reproducible.

```python
from catalogs_testkit.checkers import InMemoryReferenceChecker
from catalogs_testkit.fakers import BrandFaker, CategoryFaker, ProductFaker, SupplierFaker

brands = BrandFaker(seed=1).generate_many(5)
categories = CategoryFaker(seed=1).generate_many(3)
suppliers = SupplierFaker(seed=1).generate_many(5)
products = await ProductFaker(seed=1).generate_many(10)  # needs an async test or loop
checker = InMemoryReferenceChecker(brand_ids={1}, category_ids={1}, supplier_ids={1})
```

`ProductFaker` draws category, supplier and brand ids from the ranges 1-3, 1-5 and 1-5. Pass `category_ids=(1, 10)` and similar to match rows you saved. `InMemoryReferenceChecker` answers the brand, category and supplier existence checks from sets of ids, so domain tests need no database.

## Design notes

- Tests that use `shared_fixture` run on the session-scoped event loop, because database pools and the running app are bound to the loop that created them. The plugin applies that loop scope for you. Other async tests keep the function-scoped loop.
- `FakeHttpServer.reset()` clears registered JWKS routes; `SharedFixture.cleanup()` serves them again. Call `FakeJwtIssuer.serve_jwks` yourself if you reset the server manually.
- `shared_fixture` is one instance per pytest session, so suites with different `application_definition` fixtures (for example `src/platform/testing` and the Catalogs suites) must run in separate pytest invocations.
- Without Docker, integration tests skip with a message naming the container that failed to start.
- The RabbitMQ container emits a pika deprecation warning from `testcontainers`; it is harmless.
- On Windows, the system proxy (HKCU `Internet Settings`) can intercept loopback requests and return `500 Unable to connect`. Loopback clients that use real sockets (`request_access_token`, the Keycloak readiness probe, `LiveServer`, and `FakeHttpServer` clients) pass `trust_env=False` so the proxy is bypassed. `NO_PROXY` does not bypass it.
