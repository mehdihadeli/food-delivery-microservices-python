# Building distributions

Every member declares `uv_build` as its build backend. The root is not
packaged (`package = false`), so only apps and packages produce artifacts.

## Build one member

```bash
uv build --package platform-core
uv build --package catalogs
```

Artifacts are written to `dist/` as a wheel (`.whl`) and a source distribution
(`.tar.gz`).

## What goes in a wheel

`uv_build` uses the `src/` layout by default. It packages the import folder
(`src/platform/core/src/platform_core/`) and not the `tests/` folder, so tests never
reach a published wheel.

## Dependencies in a built wheel

A built package records its `[project] dependencies`. When a package depends on a
sibling, such as `catalogs` depending on `platform-core`, the wheel
requires that sibling by name. Publishing order matters: publish
`platform-*` packages before `catalogs`.

`[tool.uv.sources]` is used only during local development. It does not change
the published metadata.

## Check the artifact

```bash
uv run --with twine twine check dist/*
```

Or inspect the wheel with `unzip -l dist/*.whl` to confirm only expected files
are included.

## Versions

Each member has its own `version`. Bump the version in the member's
`pyproject.toml` when its public behavior changes, not for every repository
commit.
