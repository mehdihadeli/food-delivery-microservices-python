"""Resilience policies (retry, circuit breaker, bulkhead, timeout) and a resilient HTTP client."""

from platform_resiliency.bulkhead import Bulkhead
from platform_resiliency.di import ResiliencyProvider
from platform_resiliency.errors import (
    BulkheadRejectedException,
    CircuitOpenException,
    OperationTimeoutException,
)
from platform_resiliency.options import (
    BulkheadPolicyOptions,
    CircuitBreakerPolicyOptions,
    HttpClientOptions,
    PolicyOptions,
    RetryPolicyOptions,
    TimeoutPolicyOptions,
)
from platform_resiliency.pipeline import ResiliencePipeline, is_transient
from platform_resiliency.transport import (
    CORRELATION_ID_HEADER,
    ResilientTransport,
    create_http_client,
)

__all__ = [
    "CORRELATION_ID_HEADER",
    "Bulkhead",
    "BulkheadPolicyOptions",
    "BulkheadRejectedException",
    "CircuitBreakerPolicyOptions",
    "CircuitOpenException",
    "HttpClientOptions",
    "OperationTimeoutException",
    "PolicyOptions",
    "ResiliencePipeline",
    "ResiliencyProvider",
    "ResilientTransport",
    "RetryPolicyOptions",
    "TimeoutPolicyOptions",
    "create_http_client",
    "is_transient",
]
