"""Full MCP round-trips: a real client session against the real server, HTTP faked."""

import asyncio

from mcp.shared.memory import create_connected_server_and_client_session as connect

from gws_mcp import server


def _call(name: str, args: dict):
    async def run():
        async with connect(server.mcp._mcp_server) as client:
            return await client.call_tool(name, args)

    return asyncio.run(run())


class TestProtocolRoundTrip:
    def test_a_tool_call_travels_the_wire_and_returns_text(self, respx_mock):
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages"
        ).respond(json={"messages": []})

        result = _call("gmail_search", {"account": "personal", "query": "is:unread"})

        assert result.isError is False
        assert result.content[0].text == "No messages matched."

    def test_an_invalid_account_is_rejected_by_the_schema(self):
        result = _call("gmail_search", {"account": "work", "query": "x"})

        assert result.isError is True
        assert "work" in result.content[0].text

    def test_an_api_failure_surfaces_as_a_tool_error_not_a_crash(self, respx_mock):
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages"
        ).respond(500, json={"error": {"message": "backend error"}})

        result = _call("gmail_search", {"account": "personal", "query": "x"})

        assert result.isError is True
        assert "500" in result.content[0].text

    def test_the_advertised_tool_list_matches_the_contract(self):
        async def run():
            async with connect(server.mcp._mcp_server) as client:
                return await client.list_tools()

        tools = asyncio.run(run()).tools
        assert sorted(t.name for t in tools) == sorted(
            [
                "gmail_search",
                "gmail_read",
                "gmail_send",
                "gmail_modify",
                "drive_search",
                "drive_get",
                "drive_update",
                "drive_folder_create",
                "docs_create",
                "docs_update",
                "sheets_read",
                "sheets_write",
                "calendar_event_create",
            ]
        )
