# Test coverage with pytest-cov

Coverage measures which lines and branches run while the tests execute. This
repository uses `pytest-cov` (the pytest plugin) on top of `coverage.py`.

## Install

`pytest-cov` is in the `test` group:

```bash
uv add --group test pytest-cov
```

## Configure coverage

Root [pyproject.toml](../pyproject.toml):

```toml
[tool.coverage.run]
source = ["catalogs", "catalogs_testkit", "food_delivery_contracts", "platform_abstractions", "platform_core", "platform_serialization", "platform_validation", "platform_caching", "platform_resiliency", "platform_opentelemetry", "platform_health_check", "platform_web", "platform_openapi", "platform_security", "platform_persistence_postgres", "platform_persistence_mongo", "platform_persistence_eventstore", "platform_messaging", "platform_testing", "platform_ai", "platform_vectordb", "platform_ai_pydantic_ai", "platform_ai_langgraph", "platform_ai_agent_framework"]
branch = true
```

- `source` limits measurement to the import names of our libraries and app.
  Test files are not measured.
- `branch = true` records whether each `if` took both paths, not only whether
  its line ran.

## Coverage runs on every pytest call

Coverage is enabled in `addopts`, so a plain `uv run pytest` produces the report:

```text
Name                             Stmts   Miss Branch BrPart  Cover   Missing
----------------------------------------------------------------------------
...
TOTAL                              ...
Required test coverage of 80% reached.
```

The gate is set by `--cov-fail-under=80`. If total coverage drops below 80,
pytest exits non-zero and the `ci` test job fails.

## Reading the report

- `Stmts`: executable statements found.
- `Miss`: statements that did not run.
- `Branch` and `BrPart`: branch destinations, and how many were only partly taken.
- `Missing`: line numbers to inspect first.

## Trade-off: a gate versus a report

The [modern-python-project-guide](https://github.com/michalmaj/modern-python-project-guide)
reference reports coverage without `fail_under`, because a fixed threshold can
push people to write tests that only raise the number. We chose a gate of 80%
so regressions in shared libraries are caught automatically. Keep assertions
meaningful even when a number is green.

## Run a report without the gate

```bash
uv run pytest --cov-fail-under=0
```

Use this only to explore results. CI should keep the gate.
