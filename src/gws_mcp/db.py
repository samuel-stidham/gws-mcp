"""SQLite token store. File 0600, directory 0700."""

import os
import sqlite3

from .config import db_path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    alias TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    access_token TEXT NOT NULL,
    refresh_token TEXT NOT NULL,
    expiry TEXT,
    scopes TEXT,
    client_id TEXT NOT NULL,
    client_secret TEXT NOT NULL
)
"""


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    # Pre-create at 0600 so sqlite never opens a umask-mode file.
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA)
    conn.commit()
    os.chmod(path, 0o600)
    return conn


def save_account(
    alias: str,
    email: str,
    access_token: str,
    refresh_token: str,
    expiry: str | None,
    scopes: str,
    client_id: str,
    client_secret: str,
) -> None:
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO accounts "
            "(alias, email, access_token, refresh_token, expiry, scopes, client_id, client_secret) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (alias, email, access_token, refresh_token, expiry, scopes, client_id, client_secret),
        )
        conn.commit()
    finally:
        conn.close()


def update_access_token(alias: str, access_token: str, expiry: str | None) -> None:
    conn = _connect()
    try:
        conn.execute(
            "UPDATE accounts SET access_token = ?, expiry = ? WHERE alias = ?",
            (access_token, expiry, alias),
        )
        conn.commit()
    finally:
        conn.close()


def get_account(alias: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM accounts WHERE alias = ?", (alias,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None
