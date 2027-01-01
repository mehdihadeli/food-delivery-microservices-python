import sys
from pathlib import Path

import pytest
from fastmcp import Client

from platform_ai import (
    McpClientOptions,
    McpClientRegistry,
    McpServerSpec,
    McpTransport,
    create_mcp_http_app,
    create_mcp_server,
    register_agent_as_mcp_tool,
)


async def _upper(text: str) -> str:
    return text.upper()


def should_require_url_when_transport_is_http_or_sse() -> None:
    for transport in (McpTransport.HTTP, McpTransport.SSE):
        with pytest.raises(ValueError, match="requires `url`"):
            McpServerSpec(transport=transport)


def should_require_command_when_transport_is_stdio() -> None:
    with pytest.raises(ValueError, match="requires `command`"):
        McpServerSpec(transport=McpTransport.STDIO)


def should_build_matching_transport_when_spec_is_valid() -> None:
    http = McpServerSpec(transport=McpTransport.HTTP, url="http://x/mcp", headers={"a": "b"})
    sse = McpServerSpec(transport=McpTransport.SSE, url="http://x/sse")
    stdio = McpServerSpec(transport=McpTransport.STDIO, command="python", args=["-V"])

    assert type(http.to_transport()).__name__ == "StreamableHttpTransport"
    assert type(sse.to_transport()).__name__ == "SSETransport"
    assert type(stdio.to_transport()).__name__ == "StdioTransport"


def should_read_servers_when_environment_names_them(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_SERVERS__CATALOG__TRANSPORT", "http")
    monkeypatch.setenv("MCP_SERVERS__CATALOG__URL", "http://catalog/mcp")

    registry = McpClientRegistry.from_options(McpClientOptions())

    assert registry.names() == ["catalog"]
    assert registry.spec("catalog").url == "http://catalog/mcp"


def should_reject_duplicate_and_blank_names_when_adding_servers() -> None:
    registry = McpClientRegistry()
    spec = McpServerSpec(transport=McpTransport.HTTP, url="http://x")
    registry.add("a", spec)

    with pytest.raises(ValueError, match="already registered"):
        registry.add("a", spec)
    with pytest.raises(ValueError, match="blank"):
        registry.add(" ", spec)


def should_raise_key_error_when_server_is_unknown() -> None:
    with pytest.raises(KeyError, match="missing"):
        McpClientRegistry().spec("missing")


async def should_expose_agent_as_tool_when_registered_on_server() -> None:
    server = create_mcp_server("agents", version="1.0.0")
    register_agent_as_mcp_tool(server, name="shout", description="Uppercases", run=_upper)

    async with Client(server) as client:
        tools = await client.list_tools()
        result = await client.call_tool("shout", {"task": "hi"})

    assert [t.name for t in tools] == ["shout"]
    assert tools[0].description == "Uppercases"
    assert result.data == "HI"


def should_build_asgi_app_when_creating_http_app() -> None:
    server = create_mcp_server("agents")

    app = create_mcp_http_app(server, path="/mcp")

    assert any(getattr(route, "path", None) == "/mcp" for route in app.routes)


async def should_list_and_call_tools_when_server_runs_over_stdio(tmp_path: Path) -> None:
    script = tmp_path / "server.py"
    script.write_text(
        "from fastmcp import FastMCP\n"
        "s = FastMCP('s')\n"
        "@s.tool\n"
        "def add(a: int, b: int) -> int:\n"
        "    'Add two numbers.'\n"
        "    return a + b\n"
        "s.run()\n",
        encoding="utf-8",
    )
    registry = McpClientRegistry()
    registry.add(
        "math",
        McpServerSpec(transport=McpTransport.STDIO, command=sys.executable, args=[str(script)]),
    )

    tools = await registry.list_tools("math")
    answer = await registry.call_tool("math", "add", {"a": 2, "b": 3})

    assert [t.name for t in tools] == ["add"]
    assert tools[0].description == "Add two numbers."
    assert tools[0].input_schema["required"] == ["a", "b"]
    assert answer == "5"
