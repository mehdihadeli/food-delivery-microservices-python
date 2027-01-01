# pyproject.toml

Each project has one `pyproject.toml`. This repository has one at the root and
one per member. Each member file describes what that member is. The root file
describes the workspace and shared tools.

## Root file

Important tables in the root [pyproject.toml](../pyproject.toml):

| Table | Purpose |
| --- | --- |
| `[tool.uv]` | `package = false`: the root is not installable |
| `[tool.uv.workspace]` | Lists `src/platform/*` (samples excluded), `src/shared/contracts`, `src/services/catalogs` and `tests/catalogs-testkit` |
| `[dependency-groups]` | `lint`, `test`, `typecheck`, `audit`, and `dev` (which includes the others) |
| `[tool.ruff]` and `[tool.ruff.lint]` | Lint and format rules |
| `[tool.ty]` | Type checker settings |
| `[tool.pytest.ini_options]` | Test discovery, markers, and coverage gate |
| `[tool.coverage.run]` | Which packages coverage measures |

## Dependency groups

Groups are development-only and are not published with the packages:

```toml
[dependency-groups]
lint = ["ruff", "tombi>=1.12.0"]
test = ["platform-core", "catalogs", "food-delivery-contracts", "pytest", "pytest-cov", "..."]
typecheck = ["ty"]
audit = ["pip-audit>=2.10.1"]
dev = [
    { include-group = "lint" },
    { include-group = "test" },
    { include-group = "typecheck" },
    { include-group = "audit" },
    "prek>=0.6.1",
]
```

`dev` composes the other groups with `include-group`, so `--all-groups` and
`--group dev` both work.

## Member file

[src/services/catalogs/pyproject.toml](../src/services/catalogs/pyproject.toml) shows the
pattern for a deployable service:

```toml
[project]
name = "catalogs"
dependencies = ["platform-core", "food-delivery-contracts", "..."]   # runtime requirements

[project.scripts]
catalogs = "catalogs.cli:app"

[tool.uv.sources]
platform-core = { workspace = true }

[build-system]
build-backend = "uv_build"
```

(Trimmed for illustration; open the file for the full list and version pins.)

- `dependencies` are runtime requirements.
- `[project.scripts]` creates the `catalogs` command.
- `[tool.uv.sources]` resolves sibling packages from this workspace instead of
  PyPI.
- `[build-system]` uses `uv_build`, the build backend for uv projects.

Platform packages such as [platform-core](../src/platform/core/pyproject.toml)
follow the same shape but have fewer dependencies.

## Why the names differ

The distribution name in `[project] name` uses hyphens (`platform-core`).
The import name uses underscores (`platform_core`). Ruff's
`known-first-party` list uses import names, so every new package must be added
there and to the coverage `source` list.

## Tool configuration

Tools read their settings from `pyproject.toml`, so one file configures the
whole repository. See [Testing with pytest](04_testing_with_pytest.md),
[Test coverage](05_test_coverage.md), [Code quality with Ruff](06_code_quality_ruff.md),
and [Type checking with ty](07_type_checking_with_ty.md).
