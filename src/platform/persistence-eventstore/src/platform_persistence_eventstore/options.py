"""KurrentDB (EventStoreDB) connection and subscription settings."""

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class EventStoreSubscriptionOptions(BaseModel):
    """Behavior of the subscription to the `$all` stream."""

    subscription_id: str = Field(
        default="default",
        min_length=1,
        description="Names the subscription; its checkpoint is stored under this id.",
    )
    resolve_link_tos: bool = Field(
        default=False, description="Deliver the linked event instead of the link event."
    )
    ignore_deserialization_errors: bool = Field(
        default=True,
        description="Skip events this service cannot decode, such as events of other modules "
        "sharing the database. When false such an event stops the subscription.",
    )
    resubscribe_delay_seconds: float = Field(
        default=1.0,
        ge=0,
        description="Base wait before resubscribing after the subscription drops; up to the "
        "same amount of random jitter is added so instances do not reconnect in lockstep.",
    )


class EventStoreOptions(BaseSettings):
    """``EVENT_STORE_HOST``, ``EVENT_STORE_HTTP_PORT`` ... (nested: ``EVENT_STORE_X__Y``)."""

    model_config = SettingsConfigDict(env_prefix="EVENT_STORE_", env_nested_delimiter="__")

    host: str | None = Field(default=None, description="KurrentDB host name.")
    http_port: int = Field(
        default=2113, ge=1, le=65535, description="HTTP/gRPC port of the server."
    )
    tls: bool = Field(default=False, description="Connect over TLS.")
    connection_string: SecretStr | None = Field(
        default=None,
        description="Full `kurrentdb://` or `esdb://` URI; overrides `host`, `http_port`, `tls`.",
    )
    use_internal_checkpointing: bool = Field(
        default=True,
        description="Store subscription checkpoints in KurrentDB instead of process memory.",
    )
    enable_tracing: bool = Field(
        default=True, description="Instrument the client with OpenTelemetry spans."
    )
    subscription: EventStoreSubscriptionOptions = Field(
        default_factory=EventStoreSubscriptionOptions
    )

    def grpc_connection_string(self) -> str:
        """Returns the URI passed to the client.

        Raises:
            ValueError: If neither `connection_string` nor `host` is configured.
        """
        if self.connection_string is not None:
            return self.connection_string.get_secret_value()
        if not self.host:
            message = "Set EVENT_STORE_CONNECTION_STRING or EVENT_STORE_HOST."
            raise ValueError(message)
        return f"esdb://{self.host}:{self.http_port}?tls={str(self.tls).lower()}"
