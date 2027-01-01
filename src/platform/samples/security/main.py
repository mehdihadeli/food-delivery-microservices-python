"""Food e-shop security demo with platform-security, fully offline.

Validates a locally signed bearer token, evaluates a role policy, and resolves an API key. No
Keycloak server is needed; the signing secret and API key are generated at run time.

    uv run python src/platform/samples/security/main.py demo
"""

import argparse

from eshop.demo import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop security demo")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Validate a token, check a policy, resolve an API key")
    args = parser.parse_args()
    if args.command == "demo":
        run_demo()


if __name__ == "__main__":
    main()
