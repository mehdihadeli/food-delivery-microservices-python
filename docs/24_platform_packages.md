# Platform packages

`src/platform/` holds the Python port of the .NET `BuildingBlocks` solution. It is a set of independent uv workspace packages, each with its own `pyproject.toml`, tests, and import module `platform_<name>`. It is separate from `src/building-blocks/`, which is planned for removal; platform packages never import it.

## Package map

| Package (module)                                  | .NET source                                  | Python building blocks                                                     | Purpose                                                                                                                                        |
| ------------------------------------------------- | -------------------------------------------- | -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `platform-abstractions` (`platform_abstractions`) | `BuildingBlocks.Abstractions`                | `typing.Protocol`, dataclasses                                             | Interfaces for commands, queries, events, domain, persistence, messages, caching, paging, specifications. No third-party dependencies.         |
| `platform-core` (`platform_core`)                 | `BuildingBlocks.Core`                        | `mediatr`, `dishka`, `pydantic`, `uuid-utils`, `phonenumbers`, `pycountry` | Mediator and pipeline behaviors, domain base types, in-process event bus, guards, type mapper, page filters (Sieve equivalent), DI provider.   |
| `platform-serialization`                          | `Core` serialization                         | `pydantic` JSON, `msgpack`                                                 | `Serializer` implementations and the typed message envelope.                                                                                   |
| `platform-validation`                             | `BuildingBlocks.Validation`                  | `pydantic`                                                                 | Validators, validation results, and a mediator behavior that validates requests.                                                               |
| `platform-caching`                                | `BuildingBlocks.Caching`                     | `redis`, in-memory LRU                                                     | Memory, Redis, and hybrid caches, locks, invalidation pub/sub, caching behaviors.                                                              |
| `platform-resiliency`                             | `BuildingBlocks.Resiliency`                  | `tenacity`, `purgatory`, `httpx`                                           | Retry, timeout, circuit breaker, bulkhead, and a resilient `httpx` transport.                                                                  |
| `platform-opentelemetry`                          | `BuildingBlocks.OpenTelemetry`               | OpenTelemetry SDK and instrumentation packages                             | Tracing, metrics, logging setup, exporters, enrichment.                                                                                        |
| `platform-health-check`                           | `BuildingBlocks.HealthCheck`                 | `fastapi-healthchecks`, `psutil`                                           | Liveness and readiness routes, memory and disk checks, tagged checks.                                                                          |
| `platform-web`                                    | `BuildingBlocks.Web`                         | `fastapi`, `starlette-compress`, `httpx`                                   | App defaults, CORS, compression, rate limiting, versioning, problem details, endpoint modules.                                                 |
| `platform-openapi`                                | `BuildingBlocks.OpenApi`                     | FastAPI OpenAPI, `scalar-fastapi`                                          | Versioned OpenAPI documents, Scalar UI, AsyncAPI document.                                                                                     |
| `platform-security`                               | `BuildingBlocks.Security`                    | `pyjwt`, `httpx`                                                           | JWT validation, Keycloak, API keys, principals, authorization policies.                                                                        |
| `platform-persistence-postgres`                   | `BuildingBlocks.Persistence.EfCore.Postgres` | async SQLAlchemy, `asyncpg`, `alembic`, `tenacity`                         | Base model, unit of work, repositories, transaction behavior, retry, migrations, query helpers.                                                |
| `platform-persistence-mongo`                      | `BuildingBlocks.Persistence.Mongo`           | async `pymongo`, OpenTelemetry `PymongoInstrumentor`                       | Client, repository, unit of work, codec, query helpers.                                                                                        |
| `platform-persistence-eventstore`                 | `BuildingBlocks.Persistence.EventStoreDB`    | `kurrentdbclient`                                                          | Event store, aggregate store, subscriptions, checkpoints, projections.                                                                         |
| `platform-messaging` (`platform_messaging`)       | `BuildingBlocks.Messaging` (Wolverine)       | `faststream[rabbit]`, `faststream-outbox`, `sqlalchemy`                    | RabbitMQ publish and consume, transactional outbox and inbox on PostgreSQL, message host, DI provider.                                         |
| `platform-ai`                                     | `BuildingBlocks.AI` (neutral parts)          | `pydantic-settings`, `fastmcp`, `a2a-sdk`, `dishka`                        | Provider options, chat defaults, `Embedder` / `TextGenerator` protocols, agent registry, A2A cards and hosting, MCP client and server helpers. |
| `platform-vectordb`                               | `BuildingBlocks.VectorDB`                    | `qdrant-client`                                                            | Vector store protocol, Qdrant and in-memory stores, hybrid search, data ingestor.                                                              |
| `platform-ai-pydantic-ai`                         | `BuildingBlocks.AI` (framework layer)        | `pydantic-ai`                                                              | Models, embeddings, agents, agent-as-tool, MCP toolsets, A2A hosting, orchestrations.                                                          |
| `platform-ai-langgraph`                           | `BuildingBlocks.AI` (framework layer)        | `langchain`, `langgraph`, `langgraph-supervisor`, `langgraph-swarm`        | Chat models, embeddings, agents, MCP tools, A2A hosting, orchestrations.                                                                       |
| `platform-ai-agent-framework`                     | `BuildingBlocks.AI` (framework layer)        | `agent-framework`                                                          | Chat and embedding clients, agents, MCP tools, A2A hosting, workflow orchestrations.                                                           |

The AI packages are described in [Platform AI packages](26_platform_ai.md).

`platform-testing` (`platform_testing`) is a test-only package: containers, fake auth, assertions, mocking, and a pytest plugin. See [Platform testing](25_platform_testing.md).

Skipped on purpose: `Caching.AzureRedis`, `Email`, `Persistence.EfCore.AzureCosmosDB`, `Persistence.EfCore.AzurePostgres`, `Persistence.Marten`, `SerilogLogging` (use the standard `logging` module and `platform-opentelemetry`), and `AspireIntegrations` (no Python equivalent).

## Dependency rules

- `platform-abstractions` depends on nothing; `platform-core` depends only on abstractions.
- Every other package may depend on abstractions, core, and serialization, plus the few packages named in its `pyproject.toml` (`web` for `openapi` and `security`).
- Packages never depend on services, BFFs, or `src/building-blocks/`.
- Each package exposes its public API through `__init__.py` and `__all__`.

## Mediator contracts and endpoints

- `platform-abstractions` defines `Command[T]` and `Query[T]` as generic base classes for requests. The handler ABCs were removed: handlers are plain classes marked with `@Mediator.handler` and do not inherit from a platform base. `CommandBus` and `QueryBus` remain as `Protocol` container bindings only; application code dispatches through `ScopedMediator`.
- `platform_core.mediator` wraps `mediatr`. `register_handlers_from_package(package)` walks a package, imports each submodule, and registers every concrete class whose `handle` takes a `Command` or `Query`. Classes that do not match are skipped. Two different handlers for the same request type raise `ValueError`, because `mediatr` itself keeps the first registration silently.
- `reset_mediator_registry()` clears `mediatr`'s handler and behavior tables. Tests call it between cases; an autouse fixture does this in the Catalogs suite, so handlers registered with `@Mediator.handler` must be registered again in a test that needs them.
- `ScopedMediator` is the request-scoped entry point. Endpoints inject it with `mediator: FromDishka[ScopedMediator]` and call `await mediator.send(request)`. Dishka provides it per request, so endpoints never receive a bus.
- `platform_web.endpoints` exposes `map_command_endpoint`, `map_command_endpoint_with_result`, and `map_query_endpoint`. These helpers resolve `ScopedMediator` through the same `FromDishka` injection, so the caller passes only the route and models.

## Wiring with dishka

Each package that owns services ships a dishka `Provider` (for example `CoreProvider`, `MessagingProvider`). Compose the ones you need:

```python
from dishka import make_async_container

from platform_core.di import CoreProvider
from platform_messaging.di import MessagingProvider
from platform_messaging.options import MessagingOptions, RabbitMqOptions

container = make_async_container(
    CoreProvider(),
    MessagingProvider(
        rabbit_options=RabbitMqOptions(),
        messaging_options=MessagingOptions(outbox_enabled=False),
        consumes=[OrderPlaced],
    ),
)
```

Options classes use `pydantic-settings`. Environment variables use the prefix documented on the class (for example `RABBITMQ_` and `MESSAGING_`) and `__` for nested values.

## Messaging model

`platform-messaging` replaces Wolverine's durable messaging with explicit parts:

- `FastStreamDirectPublisher` publishes straight to a durable direct exchange named after the message type.
- With `outbox_enabled=True`, `OutboxMessagePersistenceService` writes messages in the caller's SQLAlchemy transaction. `OutboxRelay` publishes them to RabbitMQ after commit, and nothing is relayed after a rollback.
- Consumers write an inbox row inside the handling transaction. A duplicate delivery raises `DuplicateMessageException` and is skipped.
- `faststream-outbox` supports PostgreSQL only. The outbox relay needs every internal command and notification type registered with the `TypeMapper`.
- Consumers use `AckPolicy.NACK_ON_ERROR`; messages that cannot be decoded are dropped.

## Running the tests

```bash
uv run pytest --no-cov src/platform                       # every platform package
uv run pytest --no-cov src/platform/messaging             # one package
uv run pytest --no-cov src/platform -m "not integration"  # skip Docker tests
```

Tests marked `integration` start real services with testcontainers (PostgreSQL, MongoDB, RabbitMQ, KurrentDB, Keycloak). They skip themselves when Docker is unavailable. `just test-platform` and `just test-platform-unit` wrap these commands. Shared fixtures, containers, and assertion helpers for service tests live in `platform-testing`; see [Platform testing](25_platform_testing.md).

## Runnable samples

Each platform package has a runnable `demo` sample under `src/platform/samples/<package>/`. Run one with:

```bash
uv run python src/platform/samples/abstractions/main.py demo
uv run python src/platform/samples/testing/main.py demo
uv run python src/platform/samples/persistence-eventstore/main.py demo
uv run python src/platform/samples/persistence-postgres/main.py demo
uv run python src/platform/samples/persistence-mongo/main.py demo
uv run python src/platform/samples/messaging/main.py demo
```

The `demo` commands run offline using in-memory backends or pure query translation, even when service settings are present. For example, `messaging` publishes to the null bus and `persistence-postgres` prints a SQL clause without connecting.

### Live services with Docker Compose

The `caching`, `persistence-postgres`, `persistence-mongo`, `persistence-eventstore`, and `messaging` samples also offer a `live` command and a local Compose service. Each Compose file sets `pull_policy: missing`, so a matching local image is reused; otherwise Docker pulls it. Passwords are required variables with no defaults.

```bash
cd src/platform/samples/persistence-postgres
cp .env.example .env        # edit credentials and connection URL to match
docker compose up -d --wait
set -a; . ./.env; set +a   # export settings to the Python process
uv run python main.py live
docker compose down         # removes this Compose project's containers and network
```

Use the same steps in each sample directory. EventStore has no health check; use `docker compose up -d` and wait for startup before running its sample. The example uses a POSIX shell; in PowerShell, set the relevant connection setting with `$env:VARIABLE = "value"` before running the live command. Compose reads `.env`, but does not export its contents to the host process. Keep credentials and connection URLs consistent, including URL-encoding special characters in credentials. Adjust the URL when overriding a host port.

| Sample | Connection setting | Verified live operation |
| --- | --- | --- |
| `caching` | `CACHE_REDIS__CONNECTION_URL` | Store, retrieve, and invalidate a Redis cache entry |
| `persistence-postgres` | `POSTGRES_CONNECTION_STRING` | Insert and query rows in a temporary PostgreSQL table |
| `persistence-mongo` | `MONGO_CONNECTION_STRING`, optionally `MONGO_DATABASE_NAME` | Insert, query, and delete a uniquely identified MongoDB document |
| `persistence-eventstore` | `EVENT_STORE_CONNECTION_STRING` or `EVENT_STORE_HOST` | Append and read events from a unique stream |
| `messaging` | `RABBITMQ_CONNECTION_STRING` or `RABBITMQ_HOST` | Publish and receive an event through RabbitMQ |

The Redis keys, MongoDB document, and RabbitMQ queue and exchange are scoped to a run and normally cleaned up. EventStore retains its uniquely named stream while the service is running; its Compose service uses an in-memory database. Interruptions can leave temporary resources behind. Compose may retain anonymous database volumes after `down`; remove volumes only when their data is no longer needed.

## Deliberate differences from .NET

- Mongo tracing uses the OpenTelemetry `PymongoInstrumentor`; the options `disable_health_checks` and `disable_tracing` were dropped. A standalone MongoDB runs without real transactions.
- The event-store subscription skips the inclusive start position. Wrong expected versions raise `WrongExpectedVersionException`. Loaded event-sourced aggregates are built without `__init__`, so their state needs class-level defaults.
- Sieve becomes `platform_core.page_filters`; field names use Python `snake_case`.
