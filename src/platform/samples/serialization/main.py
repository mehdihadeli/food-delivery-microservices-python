"""Food e-shop payload serialization demo with platform-serialization.

Round-trips catalog and order payloads through JSON and MessagePack, the two wire formats
used by the caching and messaging packages.

    uv run python src/platform/samples/serialization/main.py demo
"""

import argparse

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop serialization demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Round-trip sample payloads through each format")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()


if __name__ == "__main__":
    main()
