"""Food e-shop core demo with platform-core: a command sent through ScopedMediator.

Registers a command handler with mediatr, resolves handlers through a DependencyResolver,
and sends commands through the mediator pipeline.

    uv run python src/platform/samples/core/main.py demo
"""

import argparse
import asyncio

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop core mediator demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Send commands through the mediator")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
