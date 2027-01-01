# Troubleshooting

## `uv sync --locked` fails

The lock file does not match the `pyproject.toml` files. Run:

```bash
uv lock
```

Then commit `uv.lock` with the dependency change.

## `ModuleNotFoundError: No module named 'platform_core'`

The workspace members are not installed in the active environment. Run:

```bash
uv sync --all-packages --all-groups
```

Use `uv run ...` instead of activating a different virtual environment.

## `catalogs-api` command is not found

Start it through its package:

```bash
uv run --package catalogs catalogs-api
```

## `Required test coverage of 80% not reached`

Open the `Missing` column in the report and add tests for the listed lines or
branches. If you ran a subset of tests, the gate can fail even when your tests
pass. Use `--no-cov` for quick iterations.

## pytest finds no tests in a package

Check that the test file name starts with `test_` and that the folder is under
`src/services/` or `src/platform/`. The discovery paths are set in `testpaths`. Check that
each test function name starts with `should_`, because pytest skips other names.

## `ty check` reports errors that do not appear in the editor

The editor may use a different interpreter. Check that it points to the
repository's `.venv` created by `uv sync`.

## Integration tests leave a `catalogs.db` file

The default database URL is `sqlite+aiosqlite:///./catalogs.db`, which is
relative to the current working directory. Tests use `tmp_path` and do not
create this file. Running the API from the repository root does. Set
`DATABASE__URL` to change the location:

```bash
DATABASE__URL=sqlite+aiosqlite:///./local/catalogs.db
```

Keep `*.db` files out of git. Check `.gitignore` before committing.

## prek hook fails on `detect-secrets`

Look at the flagged line. If it is a real secret, remove it and rotate the
value. If it is a harmless fixture, review it and update `.secrets.baseline`.

## Hooks run but CI fails

Run the same command CI runs:

```bash
uv run prek run --all-files
```

Local hooks can be skipped with `--no-verify`, so CI remains the source of truth.
