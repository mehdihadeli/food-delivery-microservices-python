# Resiliency

`platform_resiliency` wraps outbound async calls in a `ResiliencePipeline` that applies retry for transient errors, timeouts, circuit breakers, and bulkheads. Breakers and bulkheads are kept per named `circuit`, so one failing dependency does not block calls to another.

## Settings

`PolicyOptions` is a `pydantic-settings` class with the `POLICY_` prefix and `__` as the nesting delimiter. Defaults are used when no environment variable is set.

| Field                                        | Env var                                      | Default | Meaning                                                  |
| -------------------------------------------- | -------------------------------------------- | ------- | -------------------------------------------------------- |
| `retry.count`                                | `POLICY_RETRY__COUNT`                        | `3`     | Retries after the first attempt.                         |
| `retry.initial_delay_seconds`                | `POLICY_RETRY__INITIAL_DELAY_SECONDS`        | `0.2`   | Delay before the first retry.                            |
| `retry.maximum_delay_seconds`                | `POLICY_RETRY__MAXIMUM_DELAY_SECONDS`        | `10`    | Upper bound of a single delay.                           |
| `timeout.timeout_in_seconds`                 | `POLICY_TIMEOUT__TIMEOUT_IN_SECONDS`         | `30`    | Total time allowed for a call, including retries.        |
| `circuit_breaker.exceptions_allowed_before_breaking` | `POLICY_CIRCUIT_BREAKER__EXCEPTIONS_ALLOWED_BEFORE_BREAKING` | `4` | Transient failures that open the circuit.      |
| `circuit_breaker.duration_of_break`          | `POLICY_CIRCUIT_BREAKER__DURATION_OF_BREAK`  | `30`    | Seconds the circuit stays open before a trial call.      |
| `bulkhead.max_parallelization`               | `POLICY_BULKHEAD__MAX_PARALLELIZATION`       | `10`    | Calls allowed to run at once per circuit.                |
| `bulkhead.max_queuing_actions`               | `POLICY_BULKHEAD__MAX_QUEUING_ACTIONS`       | `5`     | Calls allowed to wait for a free slot before rejection.  |

## Pipeline

Create one `ResiliencePipeline` per process and share it. It applies the retry, timeout, circuit breaker, and bulkhead policies to each awaitable operation.

```python
import httpx

from platform_resiliency import PolicyOptions, ResiliencePipeline

pipeline = ResiliencePipeline(PolicyOptions())


async def fetch_price(sku: str) -> float:
    async with httpx.AsyncClient() as client:
        response = await client.get(f"https://prices.example/{sku}")
        response.raise_for_status()
        return float(response.json()["price"])


price = await pipeline.execute(lambda: fetch_price("sku-123"), circuit="pricing")
```

`execute` takes a zero-argument callable that returns an awaitable. Breakers and bulkheads are kept per `circuit` name, so one failing dependency does not block calls to another.

Only transient errors are retried. The default predicate `is_transient` treats transport errors, OS errors, timeouts, and 5xx `httpx` responses as transient. Other exceptions propagate on the first attempt. Pass a custom `transient=` predicate to change this.

Retried calls must be idempotent, or the callee must deduplicate. A retry repeats the whole call, including any side effects that already happened.

## Circuit breakers and bulkheads

The circuit breaker opens after `exceptions_allowed_before_breaking` transient failures and stays open for `duration_of_break` seconds. While it is open, calls fail fast instead of reaching the dependency. The bulkhead limits concurrent calls per circuit and rejects calls once the queue is full.

Set the policies through `PolicyOptions` or the `POLICY_*` environment variables, not in code, so each environment can tune them.

## Catalogs API

`src/services/catalogs` does not use the resiliency package yet. Wire it in only when an outbound dependency needs protection.

## Checking locally

```bash
uv run python -m pytest src/platform/resiliency/tests --no-cov -q
```
