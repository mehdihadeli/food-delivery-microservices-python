"""Food e-shop specification demo with platform-abstractions.

Builds a backend-neutral query specification (criteria, ordering, window) without a database.

    uv run python src/platform/samples/abstractions/main.py demo
"""

import argparse

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop abstractions demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Build a specification and print its parts")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()


if __name__ == "__main__":
    main()
