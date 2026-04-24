"""
MCP Bridge — calls AI Dev Kit MCP server tools with per-user token passthrough.

The MCP Streamable HTTP protocol returns SSE events, so we parse those
to extract the JSON-RPC result.
"""

import json
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


async def fetch_tool_definitions(mcp_url: str, token: str) -> list[dict]:
    """Fetch tool definitions from the MCP server's /mcp/tools endpoint."""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{mcp_url}/mcp/tools",
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        return resp.json()


def _parse_sse_response(body: str) -> dict:
    """Parse SSE events from MCP Streamable HTTP response.

    The response format is:
        data: {"jsonrpc":"2.0","id":1,"result":{...}}

    We extract all 'data:' lines and parse the last JSON-RPC result.
    """
    result = {}
    for line in body.split("\n"):
        line = line.strip()
        if line.startswith("data:"):
            data_str = line[5:].strip()
            if data_str:
                try:
                    parsed = json.loads(data_str)
                    if "result" in parsed or "error" in parsed:
                        result = parsed
                except json.JSONDecodeError:
                    continue
    return result


async def call_mcp_tool(
    tool_name: str,
    arguments: dict[str, Any],
    mcp_url: str,
    user_token: str,
) -> str:
    """
    Execute a tool on the MCP server using the user's OAuth token.

    Handles the MCP Streamable HTTP protocol which returns SSE events.
    """
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments},
    }

    async with httpx.AsyncClient(timeout=180) as client:
        resp = await client.post(
            f"{mcp_url}/mcp",
            json=payload,
            headers={
                "Authorization": f"Bearer {user_token}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        resp.raise_for_status()

    # Try plain JSON first
    body = resp.text
    try:
        result = resp.json()
    except json.JSONDecodeError:
        # Parse as SSE events
        result = _parse_sse_response(body)

    if not result:
        logger.warning(f"Empty MCP response for {tool_name}. Body: {body[:500]}")
        return f"Tool {tool_name} returned an empty response."

    # Extract text content from MCP result
    if "result" in result and "content" in result["result"]:
        parts = []
        for item in result["result"]["content"]:
            if item.get("type") == "text":
                parts.append(item["text"])
        return "\n".join(parts) if parts else json.dumps(result["result"])

    if "error" in result:
        error = result["error"]
        return f"Tool error: {error.get('message', 'Unknown error')}"

    return json.dumps(result)
