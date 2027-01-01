import pytest

from platform_resiliency import (
    BulkheadPolicyOptions,
    CircuitBreakerPolicyOptions,
    PolicyOptions,
    ResiliencePipeline,
    RetryPolicyOptions,
    TimeoutPolicyOptions,
)


@pytest.fixture
def options() -> PolicyOptions:
    """Fast policy: no delays between retries, generous breaker, short timeout."""
    return PolicyOptions(
        retry=RetryPolicyOptions(
            count=3, initial_delay_seconds=0, maximum_delay_seconds=0, jitter_seconds=0
        ),
        circuit_breaker=CircuitBreakerPolicyOptions(
            duration_of_break=30, exceptions_allowed_before_breaking=100
        ),
        bulkhead=BulkheadPolicyOptions(max_parallelization=10, max_queuing_actions=5),
        timeout=TimeoutPolicyOptions(timeout_in_seconds=5),
    )


@pytest.fixture
def pipeline(options: PolicyOptions) -> ResiliencePipeline:
    return ResiliencePipeline(options)
