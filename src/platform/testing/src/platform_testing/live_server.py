"""Serves the application under test on a real local socket (the `WebApplicationFactoryWithHost`
equivalent), for end-to-end tests that must go through the network stack."""

import asyncio
from collections.abc import Mapping
from typing import TYPE_CHECKING, Self

import httpx
import uvicorn
from fastapi import FastAPI

from platform_testing.auth import FakeJwtIssuer
from platform_testing.constants import ADMIN_USER, NORMAL_USER, FakeUser

if TYPE_CHECKING:
    import socket

LOOPBACK = "127.0.0.1"


class LiveServer:
    """Runs an already started application behind uvicorn on a free loopback port.

    The application's lifespan is not run again: start the app through `ApplicationFactory`
    first and pass `factory.app`. Clients are closed on `stop`.
    """

    def __init__(
        self,
        app: FastAPI,
        *,
        jwt_issuer: FakeJwtIssuer | None = None,
        startup_timeout_seconds: float = 10,
    ) -> None:
        self._app = app
        self._issuer = jwt_issuer
        self._startup_timeout = startup_timeout_seconds
        self._server: uvicorn.Server | None = None
        self._listener: socket.socket | None = None
        self._task: asyncio.Task[None] | None = None
        self._clients: list[httpx.AsyncClient] = []

    @property
    def base_url(self) -> str:
        if self._listener is None:
            message = "The live server is not started; await start() first."
            raise RuntimeError(message)
        return f"http://{LOOPBACK}:{self._listener.getsockname()[1]}"

    async def start(self) -> Self:
        if self._server is not None:
            message = "The live server is already started."
            raise RuntimeError(message)
        config = uvicorn.Config(
            self._app, host=LOOPBACK, port=0, lifespan="off", log_level="warning"
        )
        server = uvicorn.Server(config)
        self._server = server
        self._listener = config.bind_socket()
        self._task = asyncio.create_task(server.serve(sockets=[self._listener]))
        try:
            await self._wait_until_started(server, self._task)
        except BaseException:
            await self.stop()
            raise
        return self

    async def _wait_until_started(self, server: uvicorn.Server, task: asyncio.Task[None]) -> None:
        async with asyncio.timeout(self._startup_timeout):
            while not server.started:
                if task.done():
                    await task
                    message = "The live server stopped before it started."
                    raise RuntimeError(message)
                await asyncio.sleep(0.01)

    async def stop(self) -> None:
        for client in self._clients:
            await client.aclose()
        self._clients.clear()
        if self._server is not None:
            self._server.should_exit = True
        try:
            if self._task is not None:
                await self._task
        finally:
            if self._listener is not None:
                self._listener.close()
            self._server = self._listener = self._task = None

    async def __aenter__(self) -> Self:
        return await self.start()

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    def create_client(
        self,
        user: FakeUser | None = None,
        *,
        token: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> httpx.AsyncClient:
        """Creates a client for the server; `user` needs a `jwt_issuer`."""
        request_headers = dict(headers or {})
        if token is None and user is not None:
            if self._issuer is None:
                message = "Authenticated clients need LiveServer(jwt_issuer=...)."
                raise RuntimeError(message)
            token = self._issuer.issue(user)
        if token is not None:
            request_headers["Authorization"] = f"Bearer {token}"
        # trust_env=False: a system proxy must not intercept the loopback test server.
        client = httpx.AsyncClient(base_url=self.base_url, headers=request_headers, trust_env=False)
        self._clients.append(client)
        return client

    def guest_client(self) -> httpx.AsyncClient:
        return self.create_client()

    def admin_client(self) -> httpx.AsyncClient:
        return self.create_client(ADMIN_USER)

    def normal_user_client(self) -> httpx.AsyncClient:
        return self.create_client(NORMAL_USER)
