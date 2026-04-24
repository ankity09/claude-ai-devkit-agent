"""Configuration for the Claude + AI Dev Kit Agent."""

import os


WORKSPACE_HOST = (
    os.environ.get("DATABRICKS_HOST", "")
    .replace("https://", "")
    .rstrip("/")
)

LLM_ENDPOINT = os.environ.get("LLM_ENDPOINT", "databricks-claude-sonnet-4-6")

MCP_SERVER_URL = os.environ.get("MCP_SERVER_URL", "")

CHAT_APP_PORT = int(os.environ.get("CHAT_APP_PORT", "3000"))

CHAT_PROXY_TIMEOUT_SECONDS = int(
    os.environ.get("CHAT_PROXY_TIMEOUT_SECONDS", "300")
)
