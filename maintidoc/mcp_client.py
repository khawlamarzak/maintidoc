"""Etape 5a - Client MCP : appeler un outil du serveur de maintenance.

Lancer :   python -m maintidoc.mcp_client P-101 alice
"""
from __future__ import annotations

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .config import ROOT

SERVER = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], cwd=str(ROOT))


async def _call(tool: str, arguments: dict) -> dict:
    async with stdio_client(SERVER) as (read, write):          # lance le serveur et ouvre le canal
        async with ClientSession(read, write) as session:
            await session.initialize()                         # poignee de main MCP
            result = await session.call_tool(tool, arguments)  # appel de l'outil
            return json.loads(result.content[0].text)


def call_tool(tool: str, **arguments) -> dict:
    """Retourne {"ok": True, "result": ...} ou {"ok": False, "error": "..."}"""
    return asyncio.run(_call(tool, arguments))


if __name__ == "__main__":
    from mcp_server.service import issue_user_token

    equipment_id, user_id = sys.argv[1], sys.argv[2]
    out = call_tool("get_equipment_history", equipment_id=equipment_id, user_token=issue_user_token(user_id))
    print(json.dumps(out, ensure_ascii=False, indent=2))
