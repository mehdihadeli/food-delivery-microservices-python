# Code quality with Ruff

Ruff does both linting and formatting. It is configured in the root
[pyproject.toml](../pyproject.toml).

```bash
uv run ruff check .
uv run ruff format --check .
```

## Lint configuration

```toml
[tool.ruff]
line-length = 100
target-version = "py313"
src = ["src/services/catalogs/src", "src/platform/core/src", "..."]

[tool.ruff.lint]
select = ["ALL"]
ignore = ["D", "CPY", "COM812", "ISC001"]
```

- `select = ["ALL"]` enables every rule, then `ignore` removes a few.
- `D` (docstring rules) is ignored, so docstrings are optional. The packages
  still document public behavior in module docstrings.
- `COM812` and `ISC001` conflict with the formatter and are ignored.
- `src` tells Ruff which folders hold first-party modules.

## Per-file ignores for tests

```toml
[tool.ruff.lint.per-file-ignores]
"**/tests/**" = ["S101", "PLR2004", "ANN", "INP001"]
```

Tests may use `assert` (`S101`), literal numbers (`PLR2004`), unannotated
functions (`ANN`), and missing `__init__.py` files (`INP001`). Production code
gets none of these exemptions.

## Import order

```toml
[tool.ruff.lint.isort]
known-first-party = ["catalogs", "catalogs_testkit", "food_delivery_contracts", "platform_abstractions", "platform_core", "platform_serialization", "platform_validation", "platform_caching", "platform_resiliency", "platform_opentelemetry", "platform_health_check", "platform_web", "platform_openapi", "platform_security", "platform_persistence_postgres", "platform_persistence_mongo", "platform_persistence_eventstore", "platform_messaging", "platform_testing", "platform_ai", "platform_vectordb", "platform_ai_pydantic_ai", "platform_ai_langgraph", "platform_ai_agent_framework"]
```

Imports from our packages are grouped as first-party. Add new packages here.

## Format

`ruff format` replaces Black. It runs in the prek hook and in the local check
task. The `--check` form fails without rewriting files, which is what CI and
the `lint` task use.

## Fix automatically

```bash
uv run ruff check --fix .
uv run ruff format .
```

The prek hook runs `ruff check --fix`, so some issues are fixed on commit.
