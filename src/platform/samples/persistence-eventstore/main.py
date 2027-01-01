"""Food e-shop event store demo with platform-persistence-eventstore, fully in memory.

uv run python src/platform/samples/persistence-eventstore/main.py demo
"""

import argparse

from eshop.demo import run_demo, run_live


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop event store demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Append, read, detect a conflict, and checkpoint")
    subcommands.add_parser("live", help="Append and read order events in EventStore")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()
    else:
        run_live()


if __name__ == "__main__":
    main()
