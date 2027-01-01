# Command cheatsheet

Run every command from the repository root unless noted.

## Setup

```bash
uv sync --all-packages --all-groups     # install everything
uv sync --locked --all-packages --group test   # CI-style, fails on stale lock
```

## Quality checks

```bash
uv run ruff check .                     # lint
uv run ruff format --check .            # format check (no writes)
uv run ruff check --fix . && uv run ruff format .   # auto-fix
uv run ty check                         # type check
uv run prek run --all-files             # every pre-commit hook
```

## Tests and coverage

```bash
uv run pytest                           # all tests + coverage gate (80%)
uv run pytest --no-cov -k "product"     # fast, filtered run
uv run pytest src/platform/caching
uv run pytest --cov-fail-under=0        # report only, no gate
```

## Dependencies

```bash
uv add --package catalogs <name>            # runtime dependency
uv add --group test <name>                      # test dependency
uv add --package catalogs platform-core   # sibling package
uv lock --upgrade                               # refresh the lock file
uv run pip-audit                                # vulnerability scan
```

## Run and build

```bash
uv run --package catalogs catalogs-api      # start the API on 127.0.0.1:8000
uv build --package platform-core               # build a wheel and sdist
```

## just recipes

```bash
just sync
just lint
just type-check
just test
just check          # lock check + lint + type-check + test
just dev            # start catalogs
```
