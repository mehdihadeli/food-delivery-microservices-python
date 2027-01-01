"""Health probe support for MongoDB."""

from typing import Any

from pymongo import AsyncMongoClient


class MongoPinger:
    """Adapts the client to `platform_health_check.PingCheck`.

    Example:
        `PingCheck(MongoPinger(client), name="mongodb", tags=("ready",))`
    """

    def __init__(self, client: AsyncMongoClient[dict[str, Any]]) -> None:
        self._client = client

    async def ping(self) -> bool:
        """Sends the server ``ping`` command; raises when the server cannot be reached."""
        await self._client.admin.command("ping")
        return True
