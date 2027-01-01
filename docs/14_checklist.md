# Checklists

Use these lists when you start a project, add a feature, or prepare a release. Each item names the command or file that confirms it.

## New clone

- [ ] Install just and uv. Python 3.13 must be available to uv.
- [ ] Run `just sync` to create `.venv` and install all members.
- [ ] Run `just check`. It must pass before you change anything.
- [ ] Install the git hooks with `prek install`.
- [ ] Copy any local settings into `.env`. Do not commit `.env`.

## Adding a dependency

- [ ] Add it to the member that imports it: `uv add --package <member> <name>`.
- [ ] Confirm `uv.lock` changed and commit it with the `pyproject.toml` change.
- [ ] Run `just check`.
- [ ] Check `dependabot.yml` will keep it updated.

## Adding a feature slice

Follow [10_adding_a_feature_slice.md](10_adding_a_feature_slice.md).

- [ ] New folder under `features/<name>/v1/` with `endpoint.py`, the handler module, and `events.py` if it publishes events.
- [ ] Handler decorated with `@Mediator.handler` and its instance registered in `features/__init__.py` (`build_mediator`).
- [ ] Router included in `main.py`.
- [ ] Integration test in `src/services/catalogs/tests/integration/`.
- [ ] Type hints on all public functions. `just type-check` passes.

## Before opening a pull request

- [ ] `just lint` passes (`ruff check` and `ruff format --check`).
- [ ] `just type-check` passes (`ty check`).
- [ ] `just test` passes with coverage at or above 80%.
- [ ] No generated files staged (`catalogs.db`, `.coverage`, `htmlcov/`).
- [ ] PR title and description follow [12_git_commits_branches_prs.md](12_git_commits_branches_prs.md).

## Database changes

- [ ] Model change in `products/models.py` (or the relevant slice model).
- [ ] Constraint names come from `Base` naming convention. Do not name them by hand.
- [ ] A migration is added for any deployed database. `create_schema` is not enough. See [16_sqlalchemy.md](16_sqlalchemy.md).
- [ ] Tests cover the new column with a temporary SQLite file.

## Security review

- [ ] `just check` includes lock check, lint, types, and tests. Run `uv run pip-audit` locally after a dependency change; CI runs CodeQL instead.
- [ ] No secrets in code. `detect-secrets` is in the prek hooks; `.secrets.baseline` tracks known findings.
- [ ] Workflow changes pass `zizmor` (see `zizmor.yml`).

## Release (not yet automated)

The repo has no release workflow or changelog. Before tagging a version:

- [ ] Bump `version` in each changed `pyproject.toml`.
- [ ] Run `uv build` for each package you publish.
- [ ] Record the change in the PR or release notes.
