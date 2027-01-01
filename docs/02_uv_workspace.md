# uv workspace

A uv workspace lets several Python projects share one virtual environment and
one lock file. This repository uses that to keep platform libraries, shared
contracts, services, and test kits in sync.

## Python version

Two files pin the interpreter:

- `.python-version` tells uv which Python to use.
- `.python-version` pins Python 3.13. The `justfile` recipes pass `--python=3.13` to uv.

All members declare `requires-python = ">=3.13"`.

## Sync the environment

```bash
uv sync --all-packages --all-groups
```

- `--all-packages` installs every workspace member.
- `--all-groups` installs every dependency group, including `test`, `lint`,
  and `audit`.

CI uses a stricter form:

```bash
uv sync --locked --all-packages --group test
```

`--locked` fails if `uv.lock` does not match the `pyproject.toml` files. This
keeps CI from silently resolving different versions.

## Add dependencies to the right place

| Goal | Command |
| --- | --- |
| Runtime dependency for one member | `uv add --package catalogs sqlalchemy` |
| Development tool for the root | `uv add --group test pytest-cov` |
| Depend on a sibling package | `uv add --package catalogs platform-core` |

Workspace siblings are declared in the member's `[tool.uv.sources]` table as
`{ workspace = true }`. See [pyproject.toml](03_pyproject_toml.md).

A new service is listed explicitly in the root `[tool.uv.workspace] members`, gets a
`[tool.uv.sources]` entry, and joins the root `test` group when its tests import it. Run
`uv lock` afterwards and never edit `uv.lock` by hand.

## Run commands

```bash
uv run pytest                                  # root environment, all tests
uv run ruff check .                            # lint the whole repo
uv run --package catalogs catalogs serve       # start the Catalogs API
```

`uv run --package <name>` runs a command with that member's dependencies
available. The `catalogs` script is defined in
`src/services/catalogs/pyproject.toml` under `[project.scripts]`.

## Update the lock file

```bash
uv lock            # re-resolve after changing a pyproject.toml
uv lock --upgrade  # move dependencies to newer allowed versions
```

Commit `uv.lock` with the change that caused it.
