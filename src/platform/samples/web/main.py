"""Food e-shop web sample: the standard pipeline plus rate limiting and problem details."""

import argparse
import asyncio

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop web defaults demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Call the app until rate limiting and errors appear")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
