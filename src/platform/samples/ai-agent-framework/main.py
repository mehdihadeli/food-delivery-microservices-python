"""Food e-shop with Microsoft Agent Framework: product API, support agents, team review and hosting.

Set DEEPSEEK_API_KEY in the environment or the ignored root .env. Calls use the DeepSeek API.

    uv run python src/platform/samples/ai-agent-framework/main.py serve --port 8008

Modes: chat (one reply), workflow (triage workflow), team (sequential review), tool (reviewer
as a tool), serve (HTTP API), mcp (stdio MCP tool), acp (stdio ACP agent).
"""

import argparse
import asyncio
import sys

import uvicorn
from eshop.agents import build_agents
from eshop.app import create_app
from eshop.config import deepseek_options
from eshop.hosting import run_acp, run_mcp
from eshop.local import run_local

DEFAULT_MESSAGE = "My pizza arrived cold. What can I do?"


def main() -> None:
    # Model replies can contain emoji; Windows redirected stdout defaults to cp1252.
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Food e-shop with Microsoft Agent Framework")
    parser.add_argument("mode", choices=("chat", "workflow", "team", "tool", "serve", "mcp", "acp"))
    parser.add_argument("--message", default=DEFAULT_MESSAGE, help="Customer message.")
    parser.add_argument("--port", type=int, default=8008)
    args = parser.parse_args()
    options = deepseek_options()
    if args.mode == "serve":
        uvicorn.run(create_app(options, port=args.port), host="127.0.0.1", port=args.port)
        return
    if args.mode == "acp":
        _, triage = build_agents(options)
        run_acp(triage)
        return
    if args.mode == "mcp":
        _, triage = build_agents(options)
        run_mcp(triage)
        return
    asyncio.run(run_local(args.mode, options, args.message))


if __name__ == "__main__":
    main()
