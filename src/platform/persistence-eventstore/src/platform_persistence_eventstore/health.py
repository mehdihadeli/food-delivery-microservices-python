"""Health probe support for KurrentDB."""

from kurrentdbclient import AsyncKurrentDBClient


class KurrentPinger:
    """Adapts the client to `platform_health_check.PingCheck`.

    Example:
        `PingCheck(KurrentPinger(client), name="eventstore", tags=("ready",))`
    """

    def __init__(self, client: AsyncKurrentDBClient) -> None:
        self._client = client

    async def ping(self) -> bool:
        """Reads the log position; raises when the cluster cannot be reached."""
        await self._client.get_commit_position()
        return True
