# Common Questions

## Why `uv` and not `pip`?

`uv` resolves and installs the whole workspace from one `uv.lock`. It also manages the workspace members, so `uv sync` installs `catalogs` and its sibling packages together. See [02_uv_workspace.md](02_uv_workspace.md).

## Why is there one `uv.lock` at the root?

A workspace has one resolution. Locking each member separately can give two members different versions of the same library. The root `pyproject.toml` sets `[tool.uv] package = false`, and `uv.lock` is committed.

## Why `ty` and not `mypy`?

`ty` is configured in the root `pyproject.toml` with `python-version = "3.13"`. It is fast and works across the workspace without extra setup. The repo has no `mypy` configuration. See [07_type_checking_with_ty.md](07_type_checking_with_ty.md).

## Why an 80% coverage gate?

`pytest` runs with `--cov` and `--cov-fail-under=80`, with branch coverage on. A failing gate stops the test run, so coverage cannot drop silently. The threshold is a floor, not a target. See [05_test_coverage.md](05_test_coverage.md).

## Why `ruff` for both linting and formatting?

One tool, one configuration in `pyproject.toml`, and one hook in `prek`. The lint rules select `ALL`, with per-file ignores for tests. See [06_code_quality_ruff.md](06_code_quality_ruff.md).

## Why `src/` layout?

The package is installed like it would be for users, so tests import the installed code instead of files in the working directory. This catches packaging mistakes early. See [01_project_structure.md](01_project_structure.md).

## Why `prek` for git hooks?

`prek` runs the hooks from `.pre-commit-config.yaml`, covering whitespace, shellcheck, actionlint, zizmor, detect-secrets, ruff, and ty. The same checks run in CI, so a clean commit usually means a clean CI run.

## Why no Docker?

The repo has no `Dockerfile` or compose file. The API runs locally with `just dev`, and the database is a SQLite file. Containers would be a new deployment decision, not something the repo already has.

## Why SQLite by default?

It needs no server, so a fresh clone runs with `just dev`. Tests use temporary SQLite files. Switching to PostgreSQL needs a new driver and URL; see [16_sqlalchemy.md](16_sqlalchemy.md).

## Why does `create_schema` run at startup?

It makes a fresh clone usable without a migration step. It only creates missing tables, so it is not a migration tool. Production needs migrations; see [16_sqlalchemy.md](16_sqlalchemy.md#schema).

## Why are features split into `features/<name>/v1/`?

Each slice (create, get by id, list by page) owns its handler, endpoint, and events, so a change touches one folder. The version folder lets a future `v2` sit beside `v1`. See [10_adding_a_feature_slice.md](10_adding_a_feature_slice.md).

## Why do settings use `__`?

`pydantic-settings` maps `DATABASE__URL` to `settings.database.url`. The same pattern works for every nested setting. See [config.py](../src/services/catalogs/src/catalogs/config.py).

## Do I need to run `uv sync` after `git pull`?

Yes, if `uv.lock` or any `pyproject.toml` changed. `just sync` is the safe default.

## Where do I start reading the code?

Start at [main.py](../src/services/catalogs/src/catalogs/main.py) for wiring, then one feature under `features/`, then [products/models.py](../src/services/catalogs/src/catalogs/products/models.py).
