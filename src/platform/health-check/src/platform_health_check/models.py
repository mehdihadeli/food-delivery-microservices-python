"""Health result models."""

from dataclasses import dataclass, field
from enum import IntEnum


class HealthStatus(IntEnum):
    """Ordered so that ``min`` of several statuses gives the worst one."""

    UNHEALTHY = 0
    DEGRADED = 1
    HEALTHY = 2

    @property
    def label(self) -> str:
        return self.name.capitalize()


@dataclass(frozen=True, slots=True)
class HealthCheckResult:
    status: HealthStatus
    description: str | None = None
    data: dict[str, object] = field(default_factory=dict)

    @classmethod
    def healthy(
        cls, description: str | None = None, data: dict[str, object] | None = None
    ) -> "HealthCheckResult":
        return cls(HealthStatus.HEALTHY, description, data or {})

    @classmethod
    def degraded(
        cls, description: str | None = None, data: dict[str, object] | None = None
    ) -> "HealthCheckResult":
        return cls(HealthStatus.DEGRADED, description, data or {})

    @classmethod
    def unhealthy(
        cls, description: str | None = None, data: dict[str, object] | None = None
    ) -> "HealthCheckResult":
        return cls(HealthStatus.UNHEALTHY, description, data or {})


@dataclass(frozen=True, slots=True)
class HealthReportEntry:
    name: str
    status: HealthStatus
    duration_seconds: float
    tags: frozenset[str]
    description: str | None = None
    data: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class HealthReport:
    entries: tuple[HealthReportEntry, ...]
    total_duration_seconds: float

    @property
    def status(self) -> HealthStatus:
        """The worst entry status; a report without checks is healthy."""
        return min((entry.status for entry in self.entries), default=HealthStatus.HEALTHY)
