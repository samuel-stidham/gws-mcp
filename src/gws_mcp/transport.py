"""Authenticated HTTP layer: bearer injection, one 401 refresh, capped backoff."""

import datetime
import logging
import time

import httpx

from . import db
from .config import TOKEN_URI

log = logging.getLogger(__name__)

BACKOFF_SECONDS = [1, 2, 4]


class AuthError(RuntimeError):
    pass


class GoogleSession:
    def __init__(self, alias: str):
        rec = db.get_account(alias)
        if rec is None:
            raise AuthError(f"Account '{alias}' is not authenticated. Run: gws-mcp-auth {alias}")
        self.alias = alias
        self.rec = rec
        self.client = httpx.Client(timeout=30)

    def _attempt_refresh(self) -> str | None:
        """Refresh the access token. Returns an error detail, or None on success."""
        resp = self.client.post(
            TOKEN_URI,
            data={
                "client_id": self.rec["client_id"],
                "client_secret": self.rec["client_secret"],
                "refresh_token": self.rec["refresh_token"],
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            try:
                return resp.json().get("error", "") or str(resp.status_code)
            except ValueError:
                return str(resp.status_code)
        data = resp.json()
        self.rec["access_token"] = data["access_token"]
        expiry = (
            datetime.datetime.now(datetime.UTC)
            + datetime.timedelta(seconds=data.get("expires_in", 3600))
        ).isoformat()
        db.update_access_token(self.alias, data["access_token"], expiry)
        log.info("refreshed access token for %s", self.alias)
        return None

    def _refresh(self) -> None:
        detail = self._attempt_refresh()
        if detail is None:
            return
        # A re-run of gws-mcp-auth may have stored a new grant since this
        # session loaded its row. Pick it up without a server restart.
        fresh = db.get_account(self.alias)
        if fresh and fresh["refresh_token"] != self.rec["refresh_token"]:
            self.rec = fresh
            if self._attempt_refresh() is None:
                log.info("picked up re-authenticated credentials for %s", self.alias)
                return
        raise AuthError(
            f"Token refresh failed for '{self.alias}' ({detail}). Re-run: gws-mcp-auth {self.alias}"
        )

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        tried_refresh = False
        backoff_i = 0
        while True:
            headers = dict(kwargs.get("headers") or {})
            headers["Authorization"] = f"Bearer {self.rec['access_token']}"
            send_kwargs = {k: v for k, v in kwargs.items() if k != "headers"}
            resp = self.client.request(method, url, headers=headers, **send_kwargs)

            if resp.status_code == 401:
                if tried_refresh:
                    raise AuthError(
                        f"Google rejected '{self.alias}' credentials even after a token refresh. "
                        f"Re-run: gws-mcp-auth {self.alias}"
                    )
                tried_refresh = True
                self._refresh()
                continue

            if resp.status_code == 429 or (
                resp.status_code == 403 and "rateLimitExceeded" in resp.text
            ):
                if backoff_i >= len(BACKOFF_SECONDS):
                    raise RuntimeError(
                        f"Google API rate limit persisted after {len(BACKOFF_SECONDS) + 1} attempts: {url}"
                    )
                log.warning("rate limited, backing off %ss: %s", BACKOFF_SECONDS[backoff_i], url)
                time.sleep(BACKOFF_SECONDS[backoff_i])
                backoff_i += 1
                continue

            if resp.status_code >= 400:
                raise RuntimeError(f"Google API error {resp.status_code}: {resp.text[:300]}")

            return resp
