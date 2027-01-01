# Type checking with ty

This repository type-checks with `ty`, Astral's type checker, instead of mypy.
`ty` is in the `lint` dependency group and runs from the root:

```bash
uv run ty check
```

## Why ty and not mypy

The [modern-python-project-guide](https://github.com/michalmaj/modern-python-project-guide)
reference uses mypy in strict mode. This project uses `ty` because:

- it is from the same team as Ruff and uses the same configuration style,
- it is fast enough to run on every commit,
- the workspace has no mypy configuration or dependency today.

mypy is not installed and not configured in this repository. If you need its
strict checks, add it to the `lint` group and a `[tool.mypy]` table, then run
it beside `ty` in the same task.

## Configuration

Root [pyproject.toml](../pyproject.toml):

```toml
[tool.ty.environment]
python-version = "3.13"

[tool.ty.terminal]
error-on-warning = true

[tool.ty.rules]
possibly-unresolved-reference = "error"
unused-ignore-comment = "warn"
```

- `python-version` matches the interpreter pinned in `.python-version`.
- `error-on-warning` makes warnings fail the command, so CI does not pass with
  warnings ignored.
- `possibly-unresolved-reference = "error"` catches names that may be undefined
  on some code paths.
- `unused-ignore-comment = "warn"` reports stale `# type: ignore` comments.

## Where it runs

- The `just type-check` recipe, and the `check` recipe that depends on it.
- The `ty` hook in [.pre-commit-config.yaml](../.pre-commit-config.yaml), run by
  prek on every commit.
- The `lint` workflow, through `uv run prek run --all-files`.

The `tests` workflow runs pytest only, so type errors are caught by the lint
workflow rather than by tests.

## Writing typed code

- Annotate public functions and dataclass fields.
- Prefer `Protocol` for interfaces you define. Callable aliases use the `type`
  statement, as `EventSubscriber` does in `platform-core`.
- Use `Mapped[...]` with SQLAlchemy models, as `Product` does.
