"""Errors raised when a resilience policy refuses or abandons a call."""

from platform_core.exceptions import CustomException


class BulkheadRejectedException(CustomException):
    """Too many concurrent calls and the waiting queue is full."""

    def __init__(self, circuit: str) -> None:
        super().__init__(f"Bulkhead for '{circuit}' is full; call rejected.", status_code=429)
        self.circuit = circuit


class CircuitOpenException(CustomException):
    """The circuit is open after repeated failures; the call was not attempted."""

    def __init__(self, circuit: str) -> None:
        super().__init__(f"Circuit '{circuit}' is open; call not attempted.", status_code=503)
        self.circuit = circuit


class OperationTimeoutException(CustomException):
    """The total time allowed for the call elapsed."""

    def __init__(self, timeout_seconds: float) -> None:
        super().__init__(f"Operation timed out after {timeout_seconds} seconds.", status_code=504)
        self.timeout_seconds = timeout_seconds
