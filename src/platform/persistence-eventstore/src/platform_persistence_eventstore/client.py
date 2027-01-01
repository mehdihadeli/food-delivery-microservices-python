"""Creates and instruments the KurrentDB client."""

from logging import getLogger

from kurrentdbclient import AsyncKurrentDBClient
from kurrentdbclient.instrumentation.opentelemetry import KurrentDBClientInstrumentor

from platform_persistence_eventstore.options import EventStoreOptions

logger = getLogger(__name__)


async def connect_client(options: EventStoreOptions) -> AsyncKurrentDBClient:
    """Creates a client from the options and connects it to the cluster.

    Raises:
        ValueError: If no host or connection string is configured.
    """
    if options.enable_tracing:
        enable_tracing()
    client = AsyncKurrentDBClient(uri=options.grpc_connection_string())
    await client.connect()
    return client


def enable_tracing() -> None:
    """Turns on the client's OpenTelemetry instrumentation; safe to call repeatedly."""
    instrumentor = KurrentDBClientInstrumentor()
    if not instrumentor.is_instrumented_by_opentelemetry:
        instrumentor.instrument()
        logger.debug("KurrentDB client instrumentation enabled")
