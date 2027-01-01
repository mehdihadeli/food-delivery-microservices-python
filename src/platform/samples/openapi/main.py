"""Food e-shop OpenAPI sample: documents are served only in Development.

uv run python src/platform/samples/openapi/main.py demo
"""

import argparse
import asyncio

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop OpenAPI demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Show the document in Development and none in Production")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
