"""Food e-shop with platform-ai: product API, support agent, discovery, AG-UI, A2A, MCP and ACP.

The support agent is offline and deterministic, so the sample runs without API keys. Swap
`support_stream` for an LLM-backed streamer to use a real model.

    uv run python src/platform/samples/ai/main.py serve --port 8008

Modes: serve (HTTP API), mcp (stdio MCP tool), acp (stdio ACP agent).
"""

import argparse

import uvicorn
from eshop.app import create_app
from eshop.hosting import run_acp, run_mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop with platform-ai")
    parser.add_argument("mode", choices=("serve", "mcp", "acp"))
    parser.add_argument("--port", type=int, default=8008)
    args = parser.parse_args()
    if args.mode == "serve":
        uvicorn.run(create_app(args.port), host="127.0.0.1", port=args.port)
    elif args.mode == "acp":
        run_acp()
    else:
        run_mcp()


if __name__ == "__main__":
    main()
