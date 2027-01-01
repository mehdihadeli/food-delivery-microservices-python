# GitHub Actions and security

The workflows in [.github/workflows](../.github/workflows) have different
triggers, including pushes, pull requests, manual runs, and schedules. Actions
are pinned to full commit SHAs; each workflow sets `permissions: {}` at the top
and grants job-specific permissions where configured.

## Workflows

| Workflow | Job | Command | Purpose |
| --- | --- | --- | --- |
| `ci` | `lint` | `uv run ruff format --check .`, `uv run ruff check .` | Formatting and lint |
| `ci` | `type-check` | `uv run ty check .` | Type checking |
| `ci` | `test` | `uv run pytest` | Tests on Python 3.13 and 3.14 |
| `ci` | `coverage` | `uv run coverage report` | Combines coverage and writes a summary |
| `codeql` | `analyze` | CodeQL (`security-extended`) | Static security analysis of Python |
| `docs` | `build`, `deploy` | `uv run --group docs zensical build --clean` | Builds and deploys the docs to GitHub Pages |
| `zizmor` | `zizmor` | zizmor on `.github/` | Security review of the workflow files |

Jobs that check out the repository set `persist-credentials: false`. Python
jobs install uv with `astral-sh/setup-uv`.

## Locked installs

```bash
uv sync --locked --all-packages --group test
```

This command fails when `uv.lock` is out of date. CI uses a locked sync for the
type-check, test, and coverage jobs. Run `just lock-check` locally and commit
the lock file whenever a `pyproject.toml` changes.

## Dependency audit

The workflow set does not run `pip-audit` in CI. Run it locally with the `audit`
group before merging dependency changes:

```bash
uv run pip-audit
```

## Dependabot

[.github/dependabot.yml](../.github/dependabot.yml) opens update pull requests
for GitHub Actions and Python dependencies so pins stay current.

## Reading a failing run

1. Open the failed job and find the first error line, not the last.
2. For `test`, look for `FAILED` or `Required test coverage of 80% not reached`.
3. For `lint`, the ruff output names the rule; reproduce it with
   `uv run ruff check .`.
4. For `codeql` or `zizmor`, open the Security tab and read the alert.
