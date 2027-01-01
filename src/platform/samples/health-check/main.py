"""Food e-shop health probes with platform-health-check, called in-process.

Readiness (/health) covers every check. Liveness (/alive) covers only checks tagged 'live'.

    uv run python src/platform/samples/health-check/main.py demo
"""

import argparse
import asyncio

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop health check demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Probe readiness and liveness while a dependency fails")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
