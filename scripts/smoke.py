"""Manual live smoke test. Read-only. Run by hand after gws-mcp-auth.

  uv run python scripts/smoke.py [alias ...]
"""

import sys

from gws_mcp import db
from gws_mcp.config import ALIASES
from gws_mcp.transport import GoogleSession


def check(alias: str) -> bool:
    if db.get_account(alias) is None:
        print(f"[{alias}] not authenticated, skipping (run: gws-mcp-auth {alias})")
        return True
    try:
        sess = GoogleSession(alias)
        profile = sess.request(
            "GET", "https://gmail.googleapis.com/gmail/v1/users/me/profile"
        ).json()
        labels = sess.request(
            "GET", "https://gmail.googleapis.com/gmail/v1/users/me/labels"
        ).json()
        about = sess.request(
            "GET",
            "https://www.googleapis.com/drive/v3/about",
            params={"fields": "user(emailAddress),storageQuota(usage)"},
        ).json()
        files = sess.request(
            "GET",
            "https://www.googleapis.com/drive/v3/files",
            params={
                "pageSize": 1,
                "fields": "files(id,name)",
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            },
        ).json()
        print(
            f"[{alias}] OK  gmail={profile.get('emailAddress')} "
            f"labels={len(labels.get('labels', []))} "
            f"drive={about.get('user', {}).get('emailAddress')} "
            f"first_file={(files.get('files') or [{}])[0].get('name', '(none)')}"
        )
        return True
    except Exception as e:  # noqa: BLE001 - smoke summary, each account reports independently
        print(f"[{alias}] FAILED: {e}")
        return False


def main() -> None:
    aliases = sys.argv[1:] or list(ALIASES)
    ok = all([check(a) for a in aliases])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
