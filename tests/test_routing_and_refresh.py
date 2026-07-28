"""Account routing and token refresh behavior."""

import httpx
import pytest

from gws_mcp import server, transport

GMAIL_LIST = {"method": "GET", "host": "gmail.googleapis.com", "path": "/gmail/v1/users/me/messages"}
TOKEN = {"method": "POST", "host": "oauth2.googleapis.com", "path": "/token"}


class TestAccountRouting:
    def test_each_alias_sends_its_own_bearer_token(self, respx_mock):
        route = respx_mock.route(**GMAIL_LIST).respond(json={"messages": []})

        server.gmail_search("personal", "is:unread")
        server.gmail_search("professional", "is:unread")

        auth_headers = [c.request.headers["Authorization"] for c in route.calls]
        assert auth_headers == ["Bearer tok-personal", "Bearer tok-professional"]


class TestRefreshOn401:
    def test_a_401_triggers_exactly_one_refresh_then_a_retry(self, respx_mock):
        api = respx_mock.route(**GMAIL_LIST)
        api.side_effect = [
            httpx.Response(401, json={"error": {"code": 401}}),
            httpx.Response(200, json={"messages": []}),
        ]
        token = respx_mock.route(**TOKEN).respond(
            json={"access_token": "tok-fresh", "expires_in": 3600}
        )

        result = server.gmail_search("personal", "anything")

        assert result == "No messages matched."
        assert token.call_count == 1
        assert api.calls[1].request.headers["Authorization"] == "Bearer tok-fresh"

    def test_a_second_401_after_refresh_fails_loudly(self, respx_mock):
        api = respx_mock.route(**GMAIL_LIST)
        api.side_effect = [httpx.Response(401), httpx.Response(401)]
        token = respx_mock.route(**TOKEN).respond(
            json={"access_token": "tok-fresh", "expires_in": 3600}
        )

        with pytest.raises(transport.AuthError, match="gws-mcp-auth personal"):
            server.gmail_search("personal", "anything")
        assert token.call_count == 1

    def test_a_dead_refresh_token_names_the_fix(self, respx_mock):
        respx_mock.route(**GMAIL_LIST).respond(401)
        respx_mock.route(**TOKEN).respond(400, json={"error": "invalid_grant"})

        with pytest.raises(transport.AuthError, match="invalid_grant"):
            server.gmail_search("professional", "anything")


class TestRateLimit:
    def test_persistent_429_backs_off_then_surfaces_a_clear_error(self, respx_mock, monkeypatch):
        sleeps: list[int] = []
        monkeypatch.setattr(transport.time, "sleep", sleeps.append)
        respx_mock.route(**GMAIL_LIST).respond(429, json={})

        with pytest.raises(RuntimeError, match="rate limit"):
            server.gmail_search("personal", "anything")
        assert sleeps == [1, 2, 4]
