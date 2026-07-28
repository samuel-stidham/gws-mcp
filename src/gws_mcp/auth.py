"""OAuth consent flow. CLI-only entry, never an MCP tool."""

import json
import os

import httpx

from . import db
from .config import CLIENT_ID_ENV, CLIENT_SECRET_ENV, SCOPES, TOKEN_URI, expected_email


def _client_credentials() -> tuple[str, str]:
    client_id = os.environ.get(CLIENT_ID_ENV, "")
    client_secret = os.environ.get(CLIENT_SECRET_ENV, "")
    if not client_id or not client_secret:
        raise SystemExit(
            f"{CLIENT_ID_ENV} and {CLIENT_SECRET_ENV} are not set.\n"
            "Run from the repo so direnv loads them, or wrap the command:\n"
            "  safetybox exec --prefix gwsmcp -- gws-mcp-auth <alias>"
        )
    return client_id, client_secret


def authenticate(alias: str) -> str:
    """Run the loopback consent flow for one alias and persist tokens. Returns the email."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    expected = expected_email(alias)
    client_id, client_secret = _client_credentials()
    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": TOKEN_URI,
                "redirect_uris": ["http://localhost"],
            }
        },
        SCOPES,
    )
    creds = flow.run_local_server(
        port=0,
        access_type="offline",
        prompt="consent",
        authorization_prompt_message=(
            f"Opening a browser. Sign in as {expected} for account '{alias}'.\n"
            "At the unverified-app warning use Advanced, then continue."
        ),
    )
    if not creds.refresh_token:
        raise SystemExit("Google returned no refresh token. Nothing saved. Re-run the command.")

    resp = httpx.get(
        "https://gmail.googleapis.com/gmail/v1/users/me/profile",
        headers={"Authorization": f"Bearer {creds.token}"},
        timeout=30,
    )
    actual = resp.json().get("emailAddress", "") if resp.status_code == 200 else ""
    if actual.lower() != expected.lower():
        raise SystemExit(
            f"Consent came from '{actual or 'unknown'}' but alias '{alias}' expects {expected}. "
            "Nothing saved. Re-run and pick the right Google account."
        )

    db.save_account(
        alias=alias,
        email=expected,
        access_token=creds.token,
        refresh_token=creds.refresh_token,
        expiry=creds.expiry.isoformat() if creds.expiry else None,
        scopes=json.dumps(SCOPES),
        client_id=client_id,
        client_secret=client_secret,
    )
    return expected
