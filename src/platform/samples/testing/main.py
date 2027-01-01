"""Food e-shop test-double demo with platform-testing.

Generates fake data, substitutes a collaborator, and issues a token a real validator accepts.

    uv run python src/platform/samples/testing/main.py demo
"""

import argparse

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop testing demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Fake data, a substitute, and a fake JWT")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()


if __name__ == "__main__":
    main()
