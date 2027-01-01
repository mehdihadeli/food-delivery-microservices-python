# Pre-commit hooks with prek

[prek](https://prek.j178.dev/) runs the hooks in
[.pre-commit-config.yaml](../.pre-commit-config.yaml). It reads the same file
format as `pre-commit` and is installed through the `dev` group.

```bash
uv run prek install               # run hooks on every git commit
uv run prek run --all-files       # run every hook now
```

## Hooks

Hooks come from three sources.

**General hygiene** (`pre-commit-hooks`): trailing whitespace, end-of-file
newline, YAML and TOML syntax, merge-conflict markers, and private-key detection.

**Security and workflow linters**:

- `shellcheck` checks shell snippets at error severity.
- `actionlint` validates GitHub Actions workflows.
- `zizmor` finds insecure workflow patterns at medium severity and above.
- `detect-secrets` blocks new secrets against `.secrets.baseline`.

**Local Python hooks** (`language: system`, so they use the uv environment):

| Hook | Command | Notes |
| --- | --- | --- |
| `ruff-check` | `uv run ruff check --fix` | Fixes what it can |
| `ruff-format` | `uv run ruff format` | Rewrites files |
| `ty` | `uv run ty check` | Runs once for the whole repo |

## Update the baseline for secrets

If `detect-secrets` flags a value that is a test fixture, not a secret, review
it and update the baseline:

```bash
uv run detect-secrets scan --baseline .secrets.baseline
```

Never add a real credential to the baseline.

## Pin versions

Each external hook pins a full commit SHA or a version tag in `rev`. Keep these
pins when you update them, so CI and local runs use the same tool versions.
