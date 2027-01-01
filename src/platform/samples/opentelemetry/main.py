"""Food e-shop tracing and metrics demo with platform-opentelemetry.

Traces a checkout and records an order metric, then reads both back from memory. OTLP export is
disabled, so no collector is needed.

    uv run python src/platform/samples/opentelemetry/main.py demo
"""

import argparse

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop OpenTelemetry demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Trace a checkout and record a metric in memory")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()


if __name__ == "__main__":
    main()
