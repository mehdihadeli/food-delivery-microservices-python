# Python Vertical Slice Architecture

A uv workspace showing vertical slice architecture in Python, ported from the .NET `food-delivery-microservices` solution. Reusable libraries live in `src/platform/`, contracts shared by every service in `src/shared/contracts/`, and services in `src/services/`.

## Layout

- `src/services/catalogs`: FastAPI service (distribution `catalogs`, module `catalogs`) with products, brands, categories and suppliers. Each feature is a slice under `features/<feature>/v1/`. Auth is Keycloak; data is PostgreSQL; events go through a transactional outbox to RabbitMQ.
- `src/shared/contracts`: `food-delivery-contracts`, the integration events and authorization names shared by every service.
- `src/platform/*`: `platform-*` libraries (the port of the .NET `BuildingBlocks`): abstractions, core mediator and pipelines, web, security, persistence, messaging, caching, OpenTelemetry, health checks, OpenAPI, validation, AI, and the test library. See [Platform packages](docs/24_platform_packages.md).
- `tests/catalogs-testkit`, `tests/end-to-end`, `tests/load`: Catalogs fakers, end-to-end tests and the load scenario.
- `compose.yaml` and `deployments/docker-compose/configs`: local infrastructure, including Keycloak with the `food-delivery-microservices` realm, and an optional observability profile.

Dependency direction: services depend on `src/shared/` and `src/platform/`. Platform packages never depend on services or shared contracts.

## Choose your path

- New to the repo: follow the [main learning path](#main-learning-path) in order.
- Looking for a command or term: jump to [reference material](#reference-material).
- Adding a feature: start with [adding a feature slice](docs/10_adding_a_feature_slice.md).

## Main learning path

1. [Project structure](docs/01_project_structure.md): workspace layout, apps versus packages, vertical slices.
2. [uv workspace](docs/02_uv_workspace.md): syncing, locking, and running members.
3. [pyproject.toml](docs/03_pyproject_toml.md): root configuration, dependency groups, member files.
4. [Testing with pytest](docs/04_testing_with_pytest.md): discovery, unit versus integration tests, fixtures.
5. [Test coverage with pytest-cov](docs/05_test_coverage.md): branch coverage and the 80% gate.
6. [Code quality with Ruff](docs/06_code_quality_ruff.md): lint rules, per-file ignores, formatting.
7. [Type checking with ty](docs/07_type_checking_with_ty.md): configuration and why ty is used instead of mypy.
8. [Pre-commit hooks with prek](docs/08_prek_hooks.md): hooks, baseline, and pins.
9. [GitHub Actions and security](docs/09_github_actions_and_security.md): workflows, locked installs, dependency audit.
10. [Adding a feature slice](docs/10_adding_a_feature_slice.md): step-by-step use case.
11. [Building distributions](docs/11_building_distributions.md): wheels, source distributions, publishing order.
12. [Git: branches, commits, and PRs](docs/12_git_commits_branches_prs.md): naming, commit style, PR description.
13. [Common mistakes](docs/13_common_mistakes.md): frequent errors and their fixes in this repo.
14. [Checklists](docs/14_checklist.md): new clone, dependency, feature, database, and PR checks.
15. [just recipes](docs/15_just_tasks.md): every recipe, what it runs, and the raw `uv` equivalent.
16. [SQLAlchemy](docs/16_sqlalchemy.md): base, models, sessions, reads and writes, schema setup, tests.
17. [Common questions](docs/17_common_questions.md): why uv, ty, the 80% gate, SQLite, and more.
18. [From script to project](docs/18_from_script_to_project.md): how the repo grew into a workspace.
19. [Caching](docs/19_caching.md): shared memory and Redis cache factories.
20. [Messaging](docs/20_task_queues.md): FastStream RabbitMQ broker, transactional outbox, and testing.
21. [Observability](docs/21_observability.md): OpenTelemetry setup, settings, and the OTLP collector.
22. [Health checks](docs/22_health_checks.md): liveness and readiness routes with named, tagged checks.
23. [Resiliency](docs/23_resiliency.md): retry, timeouts, and named circuit breakers for outbound calls.
24. [Platform packages](docs/24_platform_packages.md): the `src/platform` port of the .NET BuildingBlocks, wiring, messaging model, and tests.
25. [Platform testing](docs/25_platform_testing.md): shared test fixtures, Testcontainers, fake auth, and the .NET-to-Python test tool mapping.
26. [Platform AI packages](docs/26_platform_ai.md): the shared AI core, vector store, and the Pydantic AI, LangGraph, and Agent Framework integrations.
27. [Catalogs and Keycloak](docs/27_catalogs_and_keycloak.md): running Catalogs against the Keycloak realm, roles, bearer tokens, and the load-test token.

## Reference material

- [Command cheatsheet](docs/cheatsheet.md): every common command in one place.
- [Glossary](docs/glossary.md): workspace, slice, mediator, behavior, and other terms.
- [Troubleshooting](docs/troubleshooting.md): common errors and their fixes.
- [Project structure](docs/01_project_structure.md): the full tree and dependency rules.
- [just recipes](docs/15_just_tasks.md) and [SQLAlchemy](docs/16_sqlalchemy.md): task and ORM reference.
- [Common questions](docs/17_common_questions.md): short answers to recurring questions.

## Commands

Requires uv and Python 3.13 (see `.python-version`). Optional: [just](https://just.systems/), which runs the recipes in the `justfile`. The Prettier recipes and `just check` also require Node.js and npm's `npx`.

```bash
uv sync --all-packages --all-groups
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest
uv run --package catalogs catalogs serve
```

## Configuration

Settings are read from environment variables with `__` as the nesting delimiter. The default database is a local SQLite file.

```bash
DATABASE__URL=sqlite+aiosqlite:///./catalogs.db
```

## API

- `POST /products` creates a product (201, `Location` header set)
- `GET /products/{product_id}` returns a product (404 problem details when missing)
- `GET /products?page=1&page_size=10` returns a page with `total` and `has_next`
