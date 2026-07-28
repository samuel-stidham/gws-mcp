"""Protocol hygiene: clean stdout and the schema token budget."""

import asyncio
import json
import subprocess
import sys

from gws_mcp import server

TOKEN_CEILING = 2000


class TestStdoutDiscipline:
    def test_importing_the_server_writes_nothing_to_stdout(self):
        proc = subprocess.run(
            [sys.executable, "-c", "import gws_mcp.server"],
            capture_output=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr.decode()
        assert proc.stdout == b""


class TestSchemaBudget:
    def test_the_full_tool_list_stays_under_the_ceiling(self):
        tools = asyncio.run(server.mcp.list_tools())
        assert len(tools) <= 13
        payload = [
            {"name": t.name, "description": t.description, "inputSchema": t.inputSchema}
            for t in tools
        ]
        approx_tokens = len(json.dumps(payload, separators=(",", ":"))) // 4
        assert approx_tokens <= TOKEN_CEILING, f"{approx_tokens} tokens exceeds {TOKEN_CEILING}"
