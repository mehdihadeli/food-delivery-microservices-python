"""Food e-shop messaging demo with platform-messaging, offline without a broker.

uv run python src/platform/samples/messaging/main.py demo
"""

import argparse

from eshop.demo import run_demo, run_live


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop messaging demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Show addressing and publish to the null bus")
    subcommands.add_parser("live", help="Publish and receive an event through RabbitMQ")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()
    else:
        run_live()


if __name__ == "__main__":
    main()
