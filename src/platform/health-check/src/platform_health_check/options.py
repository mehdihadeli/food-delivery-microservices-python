"""Health check settings (environment prefix ``HEALTH_``)."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class HealthCheckOptions(BaseSettings):
    """``HEALTH_REQUEST_TIMEOUT_SECONDS=5``, ``HEALTH_UI_URLS=localhost:8080/healthz``..."""

    model_config = SettingsConfigDict(env_prefix="HEALTH_", env_nested_delimiter="__")

    request_timeout_seconds: float = Field(
        default=5, gt=0, description="Time a single check may run before it is reported unhealthy."
    )
    expire_after_seconds: float = Field(
        default=5, ge=0, description="How long a probe response is reused (0 disables caching)."
    )
    health_path: str = Field(default="/health", description="Readiness: every check must pass.")
    alive_path: str = Field(default="/alive", description="Liveness: only checks tagged 'live'.")
    live_tag: str = Field(default="live", description="Tag that marks a check as a liveness check.")
    ui_urls: str | None = Field(
        default=None,
        description=(
            "Semicolon separated 'host:port/path' URLs. Each path serves the detailed JSON report "
            "and only answers requests whose Host header matches one of that path's hosts."
        ),
    )
    disk_path: str = Field(
        default_factory=lambda: Path.cwd().anchor,
        description="Directory whose volume is checked for free space.",
    )
    disk_minimum_free_megabytes: int = Field(
        default=1024, ge=0, description="Below this much free space the disk check is unhealthy."
    )
    private_memory_limit_megabytes: int = Field(
        default=512,
        gt=0,
        description="Process resident memory above which it is unhealthy.",
    )
    cpu_degraded_percentage: float = Field(default=80, ge=0, le=100)
    cpu_unhealthy_percentage: float = Field(default=90, ge=0, le=100)
    memory_degraded_percentage: float = Field(default=80, ge=0, le=100)
    memory_unhealthy_percentage: float = Field(default=90, ge=0, le=100)
    dns_hosts: list[str] = Field(
        default_factory=list, description="Host names that must resolve (DNS liveness check)."
    )
    tcp_endpoints: list[str] = Field(
        default_factory=list,
        description="'host:port' endpoints that must accept a connection (ping liveness check).",
    )
