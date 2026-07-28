"""Account map, scopes, and fixed endpoints."""

import os
from pathlib import Path

ALIASES = ("personal", "professional")


def expected_email(alias: str) -> str:
    """The Google address an alias must resolve to, from the environment."""
    env_name = f"GWS_MCP_{alias.upper()}_EMAIL"
    email = os.environ.get(env_name, "")
    if not email:
        raise SystemExit(
            f"{env_name} is not set. Run from the repo so direnv loads .envrc, "
            "or export it manually."
        )
    return email

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/calendar.events",
]

CLIENT_ID_ENV = "GWS_MCP_GOOGLE_CLIENT_ID"
CLIENT_SECRET_ENV = "GWS_MCP_GOOGLE_CLIENT_SECRET"

TOKEN_URI = "https://oauth2.googleapis.com/token"


def db_path() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return base / "gws-mcp" / "tokens.db"
