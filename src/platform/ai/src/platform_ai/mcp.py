"""MCP server factory and named MCP client connections shared by the framework integrations."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from fastmcp import Client, FastMCP
from fastmcp.client.transports import (
    ClientTransport,
    SSETransport,
    StdioTransport,
    StreamableHttpTransport,
)
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.applications import Starlette

from platform_ai.a2a import TextRunner


class McpTransport(StrEnum):
    """Transports used to reach an MCP server."""

    HTTP = "http"
    SSE = "sse"
    STDIO = "stdio"


class McpServerSpec(BaseModel):
    """How to connect to one MCP server."""

    transport: McpTransport = Field(description="Transport used to reach the server.")
    url: str | None = Field(default=None, description="Server URL for HTTP and SSE transports.")
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="Extra HTTP headers, for example an authorization header.",
    )
    command: str | None = Field(default=None, description="Executable for the stdio transport.")
    args: list[str] = Field(default_factory=list, description="Arguments for the stdio command.")
    env: dict[str, str] = Field(
        default_factory=dict, description="Environment for the stdio command."
    )

    @model_validator(mode="after")
    def _check_transport_fields(self) -> "McpServerSpec":
        if self.transport is McpTransport.STDIO:
            if not self.command:
                message = "The stdio transport requires `command`."
                raise ValueError(message)
        elif not self.url:
            message = f"The {self.transport.value} transport requires `url`."
            raise ValueError(message)
        return self

    def to_transport(self) -> ClientTransport:
        """Build the FastMCP client transport for this server."""
        match self.transport:
            case McpTransport.HTTP:
                return StreamableHttpTransport(url=str(self.url), headers=self.headers or None)
            case McpTransport.SSE:
                return SSETransport(url=str(self.url), headers=self.headers or None)
            case McpTransport.STDIO:
                return StdioTransport(
                    command=str(self.command),
                    args=list(self.args),
                    env=self.env or None,
                )

    def create_client(self) -> Client[Any]:
        """Create a new, not yet connected client."""
        return Client(self.to_transport())


class McpClientOptions(BaseSettings):
    """Named MCP servers, for example ``MCP_SERVERS__CATALOG__URL=http://catalog/mcp``."""

    model_config = SettingsConfigDict(env_prefix="MCP_", env_nested_delimiter="__", extra="ignore")

    servers: dict[str, McpServerSpec] = Field(
        default_factory=dict,
        description="MCP servers keyed by the name agents use to refer to them.",
    )


@dataclass(frozen=True, slots=True)
class McpToolInfo:
    """Description of a tool exposed by an MCP server."""

    name: str
    description: str | None
    input_schema: Mapping[str, Any]


class McpClientRegistry:
    """Resolves named MCP server specs into clients and tool metadata."""

    def __init__(self, servers: Mapping[str, McpServerSpec] | None = None) -> None:
        self._servers: dict[str, McpServerSpec] = dict(servers or {})

    @classmethod
    def from_options(cls, options: McpClientOptions) -> "McpClientRegistry":
        """Create a registry from configured servers."""
        return cls(options.servers)

    def add(self, name: str, spec: McpServerSpec) -> None:
        """Register a server.

        Raises:
            ValueError: When the name is blank or already registered.
        """
        if not name.strip():
            message = "MCP server name must not be blank."
            raise ValueError(message)
        if name in self._servers:
            message = f"MCP server '{name}' is already registered."
            raise ValueError(message)
        self._servers[name] = spec

    def names(self) -> list[str]:
        """Names of the registered servers."""
        return list(self._servers)

    def spec(self, name: str) -> McpServerSpec:
        """Return the spec of a registered server.

        Raises:
            KeyError: When no server has that name.
        """
        try:
            return self._servers[name]
        except KeyError:
            message = f"No MCP server is registered with the name '{name}'."
            raise KeyError(message) from None

    def create_client(self, name: str) -> Client[Any]:
        """Create a new client for a registered server."""
        return self.spec(name).create_client()

    async def list_tools(self, name: str) -> list[McpToolInfo]:
        """Connect to the server and list its tools."""
        async with self.create_client(name) as client:
            tools = await client.list_tools()
        return [
            McpToolInfo(name=t.name, description=t.description, input_schema=t.input_schema)
            for t in tools
        ]

    async def call_tool(
        self, name: str, tool: str, arguments: Mapping[str, Any] | None = None
    ) -> str:
        """Call a tool and return its result as text.

        Raises:
            RuntimeError: When the server reports a tool error.
        """
        async with self.create_client(name) as client:
            result = await client.call_tool(tool, dict(arguments or {}), raise_on_error=False)
        text = "\n".join(
            part.text for part in result.content if getattr(part, "type", None) == "text"
        )
        if result.is_error:
            message = f"MCP tool '{tool}' on server '{name}' failed: {text}"
            raise RuntimeError(message)
        return text


def create_mcp_server(
    name: str, *, version: str | None = None, instructions: str | None = None
) -> FastMCP[Any]:
    """Create an MCP server that can expose tools and agents."""
    return FastMCP(name=name, version=version, instructions=instructions)


def register_agent_as_mcp_tool(
    server: FastMCP[Any],
    *,
    name: str,
    description: str,
    run: TextRunner,
) -> None:
    """Expose an agent as an MCP tool that takes a ``task`` string and returns the agent's reply."""

    async def agent_tool(task: str) -> str:
        return await run(task)

    server.tool(agent_tool, name=name, description=description)


def create_mcp_http_app(server: FastMCP[Any], *, path: str = "/mcp") -> Starlette:
    """Return a stateless streamable-HTTP ASGI app, ready to mount into a FastAPI application."""
    return server.http_app(path=path, transport="streamable-http", stateless_http=True)
