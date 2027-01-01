"""In-process HTTP server for faking downstream services (WireMock.Net equivalent)."""

from typing import Any, Self

from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Request


class FakeHttpServer:
    """A real HTTP server on a random local port with programmable stubs.

    Because it is a real socket, any HTTP client (`httpx`, `aiohttp`, Keycloak JWKS fetches)
    can talk to it; point the application at `url` through its settings.
    """

    def __init__(self) -> None:
        self._server = HTTPServer(host="127.0.0.1", port=0)

    @property
    def url(self) -> str:
        """Base URL without a trailing slash."""
        return self._server.url_for("").rstrip("/")

    def url_for(self, path: str) -> str:
        return self._server.url_for(path)

    def start(self) -> Self:
        if not self._server.is_running():
            self._server.start()
        return self

    def stop(self) -> None:
        if self._server.is_running():
            self._server.clear()
            self._server.stop()

    def reset(self) -> None:
        """Removes every stub and the request log."""
        self._server.clear()

    def stub(  # noqa: PLR0913
        self,
        method: str,
        path: str,
        *,
        status: int = 200,
        json: Any = None,  # noqa: ANN401
        body: str | bytes | None = None,
        headers: dict[str, str] | None = None,
        query: dict[str, str] | None = None,
    ) -> None:
        """Answers `method path` (and optional query parameters) with the given response."""
        handler = self._server.expect_request(path, method=method.upper(), query_string=query)
        if body is not None:
            handler.respond_with_data(body, status=status, headers=headers)
        else:
            handler.respond_with_json(json, status=status, headers=headers)

    @property
    def requests(self) -> list[Request]:
        """Requests received so far, oldest first."""
        return [request for request, _ in self._server.log]

    def requests_to(self, path: str, method: str | None = None) -> list[Request]:
        return [
            request
            for request in self.requests
            if request.path == path and (method is None or request.method == method.upper())
        ]

    def assert_called(
        self, path: str, *, method: str | None = None, times: int | None = None
    ) -> None:
        """Asserts `path` was requested (exactly `times` when given)."""
        count = len(self.requests_to(path, method))
        if (times is None and count == 0) or (times is not None and count != times):
            expected = "at least once" if times is None else f"{times} time(s)"
            message = f"Expected {path} to be requested {expected}, was requested {count} time(s)."
            raise AssertionError(message)
