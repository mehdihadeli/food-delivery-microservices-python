"""Food e-shop menu caching demo with platform-caching LocalCache.

Caches restaurant menus with tags, shows hits and misses, and invalidates one restaurant's
entries by tag without touching the rest of the cache.

    uv run python src/platform/samples/caching/main.py demo
"""

import argparse

from eshop.demo import run_demo, run_live


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop caching demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Cache menus, hit and miss, invalidate by tag")
    subcommands.add_parser("live", help="Store and invalidate a menu in Redis")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()
    else:
        run_live()


if __name__ == "__main__":
    main()
