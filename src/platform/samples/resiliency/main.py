"""Resilient calls to a flaky payment provider, run offline with a simulated outage."""

import argparse
import asyncio

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop resiliency demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Retry a flaky payment call, then trip the circuit")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
