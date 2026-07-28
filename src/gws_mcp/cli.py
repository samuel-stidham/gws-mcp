"""Console entry point: gws-mcp-auth <alias>."""

import argparse

from .auth import authenticate
from .config import ALIASES


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="gws-mcp-auth",
        description="Authenticate one Google account for gws-mcp via browser consent.",
    )
    parser.add_argument("alias", choices=list(ALIASES), help="account alias to authenticate")
    args = parser.parse_args()
    email = authenticate(args.alias)
    print(f"Authenticated '{args.alias}' as {email}. Tokens stored.")


if __name__ == "__main__":
    main()
