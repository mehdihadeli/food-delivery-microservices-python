"""Food e-shop PostgreSQL query demo with platform-persistence-postgres.

Translates a specification offline or queries PostgreSQL in live mode.

    uv run python src/platform/samples/persistence-postgres/main.py demo
"""

import argparse

from eshop.demo import run_demo, run_live


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop PostgreSQL demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Print the SQL for a specification")
    subcommands.add_parser("live", help="Query sample data in PostgreSQL")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()
    else:
        run_live()


if __name__ == "__main__":
    main()
