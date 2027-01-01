# From Script to Project

This repo is the end state of a growth path. Each step adds structure only when the previous one stops being enough.

## Stage 1: A single script

One file, no dependencies file, run with `python script.py`. Fine for a one-off.

Move on when you need a second file, a third-party library, or a test.

## Stage 2: A package with `pyproject.toml`

```text
my-tool/
├── pyproject.toml
└── src/
    └── my_tool/
        ├── __init__.py
        └── cli.py
```

- `src/` layout so tests import the installed package.
- Dependencies declared in `pyproject.toml`.
- A `[project.scripts]` entry for the command.

Move on when a second package needs the same code.

## Stage 3: Packages inside a workspace

This repo is at this stage. The root declares the workspace:

```toml
[tool.uv]
package = false

[tool.uv.workspace]
members = ["src/services/catalogs", "src/platform/*"]
```

Shared code moves into `src/platform/`:

- `platform-core` for events and errors.
- `platform-persistence-postgres` for the SQLAlchemy `Database` and `Base`.
- `platform-web` for problem details and paging.

The app in `src/services/catalogs` depends on them with `{ workspace = true }`. See [02_uv_workspace.md](02_uv_workspace.md).

## Stage 4: Adding the gates

Once there is more than one member, add shared checks:

- `ruff` and `ty` at the root, see [06_code_quality_ruff.md](06_code_quality_ruff.md) and [07_type_checking_with_ty.md](07_type_checking_with_ty.md).
- `pytest` with a coverage gate, see [04_testing_with_pytest.md](04_testing_with_pytest.md) and [05_test_coverage.md](05_test_coverage.md).
- `prek` hooks and GitHub Actions, see [09_github_actions_and_security.md](09_github_actions_and_security.md).
- `just` recipes that run the same commands locally, see [15_just_tasks.md](15_just_tasks.md).

## Stage 5: Vertical slices in an app

Inside `catalogs`, the code is organized by feature rather than by layer. A new feature is one folder. See [10_adding_a_feature_slice.md](10_adding_a_feature_slice.md).

## When to move a step

| Signal | Move to |
| --- | --- |
| You copy a file between projects | Package in a workspace |
| Two members need different versions of a library | Check the workspace lock first; a shared version is usually the fix |
| A test needs a live database | Temporary SQLite file in a fixture, see [16_sqlalchemy.md](16_sqlalchemy.md) |
| A change touches many unrelated folders | Split the code into slices |

Do not add a stage early. A single script that works is better than a workspace with no users.
