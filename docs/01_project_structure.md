# Project structure

This repository is a `uv` workspace that uses vertical slice architecture. It is the Python port of the .NET `food-delivery-microservices` solution.

| Location | Kind | Rule |
| --- | --- | --- |
| `src/platform/` | Reusable libraries (`platform-*`, the port of the .NET `BuildingBlocks`) | Never import a service or `src/shared/`. |
| `src/shared/contracts/` | `food-delivery-contracts`: integration events and authorization names shared by every service (the .NET `Shared`) | Never imports a service. Depends only on `platform-core`. |
| `src/services/` | Deployable services. Today: `catalogs` | May depend on `src/platform/` and `src/shared/`. Never depend on another service. |
| `tests/` | Cross-service tests and test kits: `catalogs-testkit`, `end-to-end`, `load` | Test code only. |
| `src/bffs/`, `src/api-gateway/`, `src/aspire/`, `src/uis/` | Reserved placeholders | No `pyproject.toml`, so they are not uv members. |

```text
vertical-slice-monorepo/
├── pyproject.toml              # workspace root, not installable (package = false)
├── uv.lock                     # one lock file for every member
├── justfile                    # task runner
├── compose.yaml                # local infrastructure (PostgreSQL, RabbitMQ, Redis, Keycloak, ...)
├── deployments/docker-compose/ # realm file and observability configs mounted by compose.yaml
├── docker/                     # container-only files (one Dockerfile for every service)
├── docs/                       # developer guides
├── src/
│   ├── platform/               # platform-* libraries, each with its own pyproject.toml and tests
│   ├── shared/contracts/       # food-delivery-contracts
│   └── services/catalogs/      # distribution catalogs, module catalogs
└── tests/
    ├── catalogs-testkit/       # fakers for Catalogs tests
    ├── end-to-end/             # tests that drive a running service
    └── load/                   # Locust scenarios (never collected by default)
```

## Dependency direction

```text
src/services/  ──depends on──>  src/platform/, src/shared/
src/shared/    ──depends on──>  src/platform/ (platform-core only)
src/platform/  ✗  never depends on  src/services/ or src/shared/
```

Boundary tests in `src/services/catalogs/tests/dependency/` and in the contracts package fail when this direction is broken.

## Workspace root

The root `pyproject.toml` declares the workspace and shared tooling:

- `[tool.uv.workspace] members` lists `src/platform/*` (samples excluded), `src/shared/contracts`, `src/services/catalogs` and `tests/catalogs-testkit`. Services are listed explicitly because uv rejects a glob member without a `pyproject.toml`.
- `[tool.uv.sources]` marks every member as `{ workspace = true }`, and the `test` dependency group installs the members the tests import.
- `[tool.uv] package = false` means the root itself is not built or installed.
- `[tool.ruff]`, `[tool.ty]`, `[tool.pytest.ini_options]`, and `[tool.coverage.run]` configure every member from one place.

Each member uses a `src/` layout. The import name uses underscores (`platform_core`, `food_delivery_contracts`, `catalogs`) while the distribution name uses hyphens (`platform-core`, `food-delivery-contracts`). See [Platform packages](24_platform_packages.md) for the package map.

## Vertical slices in catalogs

Code is grouped by feature, not by technical layer. Each use case lives under `features/<feature>/v1/` of its aggregate package (`products/`, `brands/`, `categories/`, `suppliers/`):

```text
products/
├── models.py, value_objects.py, rules.py, events.py, exceptions.py   # domain model
├── persistence.py                                                      # SQLAlchemy mapping
└── features/
    └── creating_product/v1/
        ├── create_product.py   # command, result and handler
        ├── validator.py        # request validation
        └── endpoint.py         # HTTP route, request and response models
```

Adding or changing a use case touches one folder. The `v1` suffix lets a breaking change ship as `v2` beside the old slice. See [Adding a feature slice](10_adding_a_feature_slice.md).

## Where tests live

| Location | Kind |
| --- | --- |
| `src/platform/<name>/tests/` | Unit tests for a platform package |
| `src/shared/contracts/tests/` | Contract validation, wire format, and dependency boundary |
| `src/services/catalogs/tests/unit/` | Domain model and handlers, no containers |
| `src/services/catalogs/tests/integration/` | HTTP, PostgreSQL, RabbitMQ and Redis through testcontainers |
| `src/services/catalogs/tests/dependency/` | The DI container resolves every registered type |
| `tests/end-to-end/catalogs/` | A running service with Keycloak, over real HTTP |
| `tests/load/catalogs/` | Locust scenario, run on demand |

See [Testing with pytest](04_testing_with_pytest.md) for how they run.
