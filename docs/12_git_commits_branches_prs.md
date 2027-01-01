# Git: Branches, Commits, and Pull Requests

This page describes the conventions this repository follows. The repo has no `CONTRIBUTING.md`, PR template, or commit-lint hook, so these rules are conventions, not enforced checks. CI (see [09_github_actions_and_security.md](09_github_actions_and_security.md)) still runs on every pull request.

## Branch names

Use `<type>/<short-description>` with lowercase words joined by hyphens:

```text
feat/products-page-size-limit
fix/sqlite-path-on-windows
docs/sqlalchemy-guide
chore/bump-ruff
```

Keep `main` releasable. Do all work on a branch, not on `main`.

## Commit messages

Use `<type>: <description>` in the imperative mood, under about 72 characters:

```text
feat: add page_size upper bound to products listing
fix: resolve sqlite path with as_posix in tests
docs: add just task reference
```

Common types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`.

Commit small, logical steps. A commit should leave the tests passing.

## Pull request title and description

Use the same `<type>: <description>` form for the PR title. Describe it with these sections:

```markdown
## Summary
One or two sentences on what changed.

## Why
The problem or requirement behind the change.

## Changes
- Bullet list of the notable edits, by file or slice.

## Notes
- Anything a reviewer should check: migrations, config keys, follow-ups.
- Commands you ran, for example `just check`.
```

## Before you open a PR

1. Run `just check` (see [15_just_tasks.md](15_just_tasks.md)).
2. Review your own diff in the PR view.
3. Confirm no generated files are staged: `catalogs.db`, `.coverage`, `htmlcov/`, `.venv/`. These are in [.gitignore](../.gitignore).
4. Keep the PR focused. One feature slice or one fix per PR is easier to review.

## After review

Push new commits to the same branch rather than force-pushing over review comments. Squash or rebase only when a reviewer asks, or when the history is noise.
</content>
