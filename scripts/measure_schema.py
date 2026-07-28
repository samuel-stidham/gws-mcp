"""Measure the serialized tool-schema size of gws-mcp, or of any stdio MCP server.

Usage:
  uv run python scripts/measure_schema.py
  uv run python scripts/measure_schema.py --probe CMD [ARG ...]

Token counts are approximated as chars/4. The same method is applied to both
servers, so the comparison holds even though absolute numbers are estimates.
"""

import argparse
import asyncio
import json
import sys


def serialize(tools) -> str:
    payload = [
        {"name": t.name, "description": t.description, "inputSchema": t.inputSchema}
        for t in tools
    ]
    return json.dumps(payload, separators=(",", ":"))


def report(label: str, tools) -> None:
    text = serialize(tools)
    print(f"{label}: {len(tools)} tools, {len(text)} chars, ~{len(text) // 4} tokens")


async def probe(command: str, args: list[str], extra_env: dict[str, str]) -> list:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, get_default_environment, stdio_client

    # The SDK allowlist keeps secrets (client credentials, safetybox globals)
    # out of the child process; pass --env for anything the probed server needs.
    env = {**get_default_environment(), **extra_env}
    params = StdioServerParameters(command=command, args=args, env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return (await session.list_tools()).tools


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--probe", nargs=argparse.REMAINDER, default=None)
    parsed = parser.parse_args()

    if parsed.probe:
        extra_env = dict(kv.split("=", 1) for kv in parsed.env)
        tools = asyncio.run(probe(parsed.probe[0], parsed.probe[1:], extra_env))
        report(" ".join(parsed.probe), tools)
        return

    from gws_mcp import server

    tools = asyncio.run(server.mcp.list_tools())
    report("gws-mcp", tools)
    if len(serialize(tools)) // 4 > 2000:
        print("OVER the 2000-token ceiling", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
