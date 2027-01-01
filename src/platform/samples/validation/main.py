"""Food e-shop request validation demo with platform-validation.

Validates order requests with a RuleValidator before they reach a handler. Invalid requests
raise RequestValidationException with one ValidationFailure per broken rule.

    uv run python src/platform/samples/validation/main.py demo
"""

import argparse
import asyncio

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop request validation demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Validate valid and invalid order requests")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(run_demo())


if __name__ == "__main__":
    main()
