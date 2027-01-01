# Testing with pytest

pytest runs every test in the workspace from the root:

```bash
uv run pytest
```

## Discovery

The root [pyproject.toml](../pyproject.toml) sets:

```toml
[tool.pytest.ini_options]
testpaths = ["apps", "packages"]
addopts = "-ra --strict-markers --import-mode=importlib --cov --cov-report=term-missing --cov-fail-under=80"
python_functions = ["should_*"]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
```

- `testpaths` searches both `src/` and `tests/`.
- `python_functions` collects only functions named `should_*`. A `test_*` function is silently skipped, so use the naming convention below.
- `--import-mode=importlib` lets test files in different members share names
  such as `test_events.py` without clashing, and avoids `sys.path` edits.
- `--strict-markers` rejects misspelled markers.
- `asyncio_mode = "auto"` runs `async def` tests and async fixtures with
  pytest-asyncio, so tests do not need `@pytest.mark.asyncio`.

## Two kinds of tests

**Unit tests** live beside each library and check behavior without HTTP:

```python
async def should_deliver_event_to_subscribers_of_its_type_when_published() -> None:
    publisher = EventPublisher()
    received: list[object] = []

    async def subscriber(event: object) -> None:
        received.append(event)

    publisher.subscribe(ProductCreated, subscriber)
    await publisher.publish(ProductCreated(product_id=1))

    assert received == [ProductCreated(product_id=1)]
```

**Integration tests** start the real application factory with a temporary
SQLite file and call it through `httpx.AsyncClient`:

```python
async def should_create_product_and_return_location_when_payload_is_valid(
    client: AsyncClient,
) -> None:
    response = await client.post("/products", json=_product_payload())

    assert response.status_code == 201
```

## Fixtures

[src/services/catalogs/tests/conftest.py](../src/services/catalogs/tests/conftest.py)
defines two fixtures:

- `app` creates the app with `DatabaseSettings` pointing at `tmp_path`, then
  enters `router.lifespan_context` so the schema is created.
- `client` wraps `app` in `ASGITransport`, so no server port is opened.

Each test gets a fresh database because `tmp_path` is unique per test.

## Naming

Every test function is named `should_<expected_behavior>_when_<condition>` in
snake_case, the standard Python convention, for example
`should_return_not_found_when_product_does_not_exist`. Names describe behavior
rather than implementation. pytest collects only `should_*` functions. The
per-file ignores for `tests/` also allow `assert` statements and magic numbers.

## Run a subset

```bash
uv run pytest src/platform/caching             # one package
uv run pytest src/services/catalogs/tests/integration    # one folder
uv run pytest -k "not_found"                         # by name
```

Coverage still runs with a subset, so the 80% gate may fail on a partial run.
Use `--no-cov` for quick local iterations:

```bash
uv run pytest --no-cov -k "product"
```

See [Test coverage with pytest-cov](05_test_coverage.md) for the coverage gate.
