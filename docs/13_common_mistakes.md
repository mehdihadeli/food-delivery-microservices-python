# Common Mistakes

Each entry lists the symptom, the cause, and the fix as it applies to this repo.

## 1. Running `pip install` inside the workspace

**Symptom:** the environment drifts from `uv.lock`, and `uv run` reinstalls packages.

**Fix:** use `uv add`, `uv remove`, and `uv sync`. Or run `just sync`. See [02_uv_workspace.md](02_uv_workspace.md).

## 2. Adding a dependency to the wrong package

**Symptom:** `ImportError` in one app, but it works from the root.

**Cause:** `sqlalchemy` was added to the root instead of the member that imports it.

**Fix:** add it to the member:

```bash
uv add --package catalogs sqlalchemy
```

## 3. Forgetting a workspace source

**Symptom:** a member imports a sibling package but `uv` installs it from PyPI, or fails to resolve it.

**Fix:** list it as a dependency and under `[tool.uv.sources]` with `{ workspace = true }`, as `catalogs` does for `platform-persistence-postgres`.

## 4. Editing `uv.lock` by hand

**Fix:** never edit it. Run `uv lock` or `uv sync` after changing a `pyproject.toml`. Commit the updated lock with the dependency change.

## 5. Committing generated files

**Symptom:** `catalogs.db`, `.coverage`, or `htmlcov/` shows up in `git status`.

**Fix:** these are already in [.gitignore](../.gitignore). If you see them as tracked, run `git rm --cached <file>`.

## 6. Hardcoding the database URL

**Symptom:** tests write to the dev `catalogs.db`, or production points at SQLite.

**Fix:** the URL comes from `DATABASE__URL`, with the default in `config.py`. Tests pass a temporary URL through `Settings(database=DatabaseSettings(url=...))`, as [conftest.py](../src/services/catalogs/tests/conftest.py) does. See [16_sqlalchemy.md](16_sqlalchemy.md).

## 7. Using `create_all` in production

**Symptom:** a schema change in a deployed database is silently skipped, because `create_all` only creates missing tables.

**Fix:** `Database.create_schema` is for development and tests. Add migrations (for example Alembic) before a real deployment. The lifespan comment in [main.py](../src/services/catalogs/src/catalogs/main.py) says the same.

## 8. Forgetting to commit a session

**Symptom:** a write request returns success, but the row is absent on the next read.

**Fix:** writes must call `await session.commit()`. `CreateProductHandler` does this after `session.add(product)`.

## 9. Reading a stale object after commit

**Symptom:** accessing an attribute after commit triggers a lazy load, which fails in async code.

**Cause:** the default `expire_on_commit=True` expires attributes on commit.

**Fix:** this repo sets `expire_on_commit=False` in `Database`. Keep it unless you add explicit refreshes. See [16_sqlalchemy.md](16_sqlalchemy.md).

## 10. Using the wrong tool for types

**Symptom:** you ran `mypy` and it found different issues than CI.

**Fix:** the repo type-checks with `ty`, configured in the root `pyproject.toml`. Run `just type-check`. See [07_type_checking_with_ty.md](07_type_checking_with_ty.md).

## 11. Ignoring a failing coverage gate

**Symptom:** `pytest` fails with "Required test coverage of 80% not reached".

**Fix:** add tests for the new code. Do not lower `--cov-fail-under` to make the run pass. See [04_testing_with_pytest.md](04_testing_with_pytest.md) and [05_test_coverage.md](05_test_coverage.md).

## 12. Skipping hooks and CI

**Symptom:** a PR fails lint or security in CI after it looked fine locally.

**Fix:** run `just check` before you push. Install the hooks with `prek install` so they run on every commit. See [14_checklist.md](14_checklist.md).

## 13. Large, mixed pull requests

**Symptom:** reviewers cannot follow the change, and bugs hide in unrelated edits.

**Fix:** split by concern (for example, a new endpoint in one PR, a formatting change in another). See [12_git_commits_branches_prs.md](12_git_commits_branches_prs.md).
