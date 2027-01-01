"""Food e-shop MongoDB query demo with platform-persistence-mongo, fully offline.

uv run python src/platform/samples/persistence-mongo/main.py demo
"""

import argparse

from eshop.demo import run_demo, run_live


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop MongoDB demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Print the filter and sort for a specification")
    subcommands.add_parser("live", help="Query a sample restaurant in MongoDB")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()
    else:
        run_live()


if __name__ == "__main__":
    main()
