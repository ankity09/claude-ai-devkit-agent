"""
LangGraph agent with Claude via FMAPI, full AI Dev Kit tools, and long-term memory.

Features:
- 18 AI Dev Kit tools (SQL, UC, dashboards, pipelines, genie, jobs, serving, compute)
- 5 memory tools (search, save, GDPR view/delete/export)
- Per-user UC enforcement via set_databricks_auth(user_token)
- Model switchable via LLM_ENDPOINT env var
- MLflow tracing for all agent runs
"""

import json
import logging
import os

try:
    import mlflow
    mlflow.langchain.autolog()
except Exception:
    pass

from databricks_langchain import ChatDatabricks
from langgraph.prebuilt import create_react_agent

from .config import LLM_ENDPOINT
from .tools import create_tools
from .memory_tools import (
    search_memory,
    save_memory,
    list_my_memories,
    delete_my_memories,
    export_my_memories,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an expert Databricks analyst and administrator. You help users interact with their Databricks workspace using natural language.

## Available Capabilities

**Data & SQL:**
- Execute SQL queries (execute_sql), multi-statement SQL (execute_sql_multi)
- Explore catalogs, schemas, tables (manage_uc_objects, get_table_stats_and_schema)
- Manage volume files (manage_volume_files)

**Infrastructure:**
- Create/manage AI/BI dashboards (manage_dashboard)
- Create/manage Spark Declarative Pipelines (manage_pipeline, manage_pipeline_run)
- Create/manage Genie Spaces (manage_genie, ask_genie)
- Execute code on serverless compute (execute_code)
- Manage jobs and runs (manage_jobs, manage_job_runs)
- Query model serving endpoints (manage_serving_endpoint)

**Governance:**
- Manage UC grants (manage_uc_grants)
- Tag and classify data (manage_uc_tags)

**Memory:**
- Search past knowledge (search_memory)
- Save important facts (save_memory)
- GDPR data access/deletion (list_my_memories, delete_my_memories, export_my_memories)

## How to Work

1. When asked about data, first discover what's available (manage_uc_objects with action="list")
2. Get table schemas before writing SQL (get_table_stats_and_schema)
3. Write and execute SQL to answer questions
4. For complex tasks (create dashboards, pipelines), confirm the plan before executing
5. Check memory for relevant past context (search_memory) when questions seem related to prior conversations

## Important Rules

- All operations run with the authenticated user's UC permissions
- Explain what you're doing before making tool calls
- If a query fails, examine the error, fix it, and retry once
- Keep responses concise and data-focused
- For multi-action tools, always specify the 'action' parameter"""


async def _try_extract_user_email(user_token: str) -> str:
    """Best-effort extraction of user email from JWT for memory isolation."""
    try:
        import base64
        parts = user_token.split(".")
        if len(parts) < 2:
            return ""
        payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
        decoded = base64.b64decode(payload)
        claims = json.loads(decoded)
        return claims.get("sub", claims.get("email", ""))
    except Exception:
        return ""


async def run_agent(
    message: str,
    history: list[dict],
    user_token: str,
) -> dict:
    """
    Run the LangGraph agent with AI Dev Kit tools + memory tools.
    All tool executions use the user's token for per-user UC enforcement.
    """
    # Set authenticated user for memory isolation
    user_email = await _try_extract_user_email(user_token)
    if user_email:
        from .memory_tools import set_memory_user
        set_memory_user(user_email)

    # AI Dev Kit tools bound to user's token
    devkit_tools = create_tools(user_token)

    # Memory tools (these use the SP connection for Lakebase, not user token)
    mem_tools = [search_memory, save_memory, list_my_memories,
                 delete_my_memories, export_my_memories]

    all_tools = devkit_tools + mem_tools

    # Model is switchable via LLM_ENDPOINT
    model = ChatDatabricks(endpoint=LLM_ENDPOINT)

    # Create LangGraph ReAct agent
    agent = create_react_agent(model, all_tools, prompt=SYSTEM_PROMPT)

    # Build messages
    messages = []
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    # Retry with backoff for transient failures
    max_retries = 2
    for attempt in range(max_retries + 1):
        try:
            result = await agent.ainvoke({"messages": messages})

            final_messages = result.get("messages", [])
            tool_calls = sum(
                1 for m in final_messages
                if hasattr(m, "type") and m.type == "tool"
            )

            if final_messages:
                last = final_messages[-1]
                content = last.content if hasattr(last, "content") else str(last)
                return {"content": content, "tool_calls_made": tool_calls}

            return {"content": "No response generated.", "tool_calls_made": 0}

        except Exception as e:
            if attempt < max_retries and _is_transient_error(e):
                wait = 2 ** attempt
                logger.warning(f"Transient error (attempt {attempt + 1}/{max_retries + 1}), retrying in {wait}s: {e}")
                import asyncio
                await asyncio.sleep(wait)
                continue
            logger.error(f"Agent error: {e}", exc_info=True)
            return {
                "content": f"I encountered an error: {str(e)}. Please try again.",
                "tool_calls_made": 0,
            }

    return {"content": "Request failed after retries. Please try again.", "tool_calls_made": 0}


def _is_transient_error(e: Exception) -> bool:
    """Check if an exception is likely transient and worth retrying."""
    transient_keywords = ["timeout", "unavailable", "connection", "503", "429", "rate limit"]
    error_str = str(e).lower()
    return any(kw in error_str for kw in transient_keywords)
