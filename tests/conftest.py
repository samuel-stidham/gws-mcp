import pytest

from gws_mcp import db, gmail, server


@pytest.fixture(autouse=True)
def token_store(tmp_path, monkeypatch):
    """Given a fresh token DB holding both accounts with distinct access tokens."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    db.save_account(
        "personal", "dqfan2012@gmail.com", "tok-personal", "rtok-personal", None, "[]", "cid", "csec"
    )
    db.save_account(
        "professional",
        "samuelstidham7@gmail.com",
        "tok-professional",
        "rtok-professional",
        None,
        "[]",
        "cid",
        "csec",
    )
    server._sessions.clear()
    gmail._label_cache.clear()
    yield
    server._sessions.clear()
    gmail._label_cache.clear()
