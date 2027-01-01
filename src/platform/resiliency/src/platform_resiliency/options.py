"""Resilience settings, bindable from environment variables with ``__`` for nesting.

Examples: ``POLICY_RETRY__COUNT=5`` and ``POLICY_CIRCUIT_BREAKER__DURATION_OF_BREAK=60``.
"""

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BulkheadPolicyOptions(BaseModel):
    max_parallelization: int = Field(
        default=10, ge=1, description="Calls allowed to run at the same time per circuit."
    )
    max_queuing_actions: int = Field(
        default=5, ge=0, description="Calls allowed to wait for a free slot before rejection."
    )


class CircuitBreakerPolicyOptions(BaseModel):
    duration_of_break: float = Field(
        default=30, gt=0, description="Seconds the circuit stays open before a trial call."
    )
    exceptions_allowed_before_breaking: int = Field(
        default=4, ge=1, description="Transient failures that open the circuit."
    )


class RetryPolicyOptions(BaseModel):
    count: int = Field(default=3, ge=0, description="Retries after the first attempt.")
    backoff_power: float = Field(
        default=2, ge=1, description="Delay multiplier between attempts (exponential base)."
    )
    initial_delay_seconds: float = Field(
        default=0.2, ge=0, description="Delay before the first retry."
    )
    maximum_delay_seconds: float = Field(
        default=10, ge=0, description="Upper bound of a single delay."
    )
    jitter_seconds: float = Field(
        default=0.1, ge=0, description="Random extra delay added to every wait."
    )


class TimeoutPolicyOptions(BaseModel):
    timeout_in_seconds: float = Field(
        default=30, gt=0, description="Total time allowed for a call including retries."
    )


class PolicyOptions(BaseSettings):
    """Defaults mirror the shared policy of the .NET building block."""

    model_config = SettingsConfigDict(env_prefix="POLICY_", env_nested_delimiter="__")

    bulkhead: BulkheadPolicyOptions = Field(default_factory=BulkheadPolicyOptions)
    circuit_breaker: CircuitBreakerPolicyOptions = Field(
        default_factory=CircuitBreakerPolicyOptions
    )
    retry: RetryPolicyOptions = Field(default_factory=RetryPolicyOptions)
    timeout: TimeoutPolicyOptions = Field(default_factory=TimeoutPolicyOptions)


class HttpClientOptions(BaseModel):
    """Base type for typed per-service HTTP client settings."""

    base_address: str = Field(min_length=1, description="Root URL of the remote service.")
