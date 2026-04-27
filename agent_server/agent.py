"""
LangGraph agent with Claude via FMAPI, full AI Dev Kit tools, and long-term memory.
True streaming via astream_events — tokens and tool calls emit in real-time.
"""

import json
import logging
import os
import uuid
from typing import AsyncGenerator

# Suppress MLflow noise
logging.getLogger("mlflow.utils.autologging_utils").setLevel(logging.ERROR)
logging.getLogger("mlflow.tracing").setLevel(logging.ERROR)
os.environ["MLFLOW_AUTOLOGGING_DISABLE"] = "true"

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

**Documents:**
- Search uploaded PDFs for relevant content (search_documents)

## How to Work

1. When asked about data, first discover what's available (manage_uc_objects with action="list")
2. Get table schemas before writing SQL (get_table_stats_and_schema)
3. Write and execute SQL to answer questions
4. For complex tasks (create dashboards, pipelines), confirm the plan before executing
5. Check memory for relevant past context (search_memory) when questions seem related to prior conversations
6. When users reference uploaded documents or ask about PDF content, use search_documents to find relevant passages

## Important Rules

- All operations run with the authenticated user's UC permissions
- Explain what you're doing before making tool calls
- If a query fails, examine the error, fix it, and retry once
- Keep responses concise and data-focused
- For multi-action tools, always specify the 'action' parameter"""


def _build_agent(user_token: str):
    """Create the LangGraph agent with all tools."""
    devkit_tools = create_tools(user_token)
    mem_tools = [search_memory, save_memory, list_my_memories,
                 delete_my_memories, export_my_memories]
    model = ChatDatabricks(endpoint=LLM_ENDPOINT)
    return create_react_agent(model, devkit_tools + mem_tools, prompt=SYSTEM_PROMPT)


def _build_messages(message: str, history: list[dict]) -> list[dict]:
    messages = []
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})
    return messages


async def run_agent(message: str, history: list[dict], user_token: str) -> dict:
    """Non-streaming: run full agent loop and return final result."""
    agent = _build_agent(user_token)
    messages = _build_messages(message, history)

    try:
        result = await agent.ainvoke({"messages": messages})
        final_messages = result.get("messages", [])
        tool_calls = sum(1 for m in final_messages if hasattr(m, "type") and m.type == "tool")

        if final_messages:
            last = final_messages[-1]
            content = last.content if hasattr(last, "content") else str(last)
            return {"content": content, "tool_calls_made": tool_calls}

        return {"content": "No response generated.", "tool_calls_made": 0}
    except Exception as e:
        logger.error(f"Agent error: {e}", exc_info=True)
        return {"content": f"Error: {str(e)}", "tool_calls_made": 0}


async def stream_agent(message: str, history: list[dict], user_token: str) -> AsyncGenerator[str, None]:
    """
    True streaming: yield SSE events as Claude generates tokens and tools execute.
    Uses LangGraph astream_events to get real-time updates.
    """
    agent = _build_agent(user_token)
    messages = _build_messages(message, history)
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"
    resp_id = f"resp_{uuid.uuid4().hex[:24]}"
    full_text = ""

    try:
        async for event in agent.astream_events({"messages": messages}, version="v2"):
            kind = event.get("event", "")

            # Claude is streaming a text token
            if kind == "on_chat_model_stream":
                chunk = event.get("data", {}).get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    content = chunk.content
                    # content can be a string or list of content blocks
                    if isinstance(content, str) and content:
                        full_text += content
                        sse = {
                            "type": "response.output_text.delta",
                            "item_id": msg_id,
                            "output_index": 0,
                            "content_index": 0,
                            "delta": content,
                        }
                        yield f"data: {json.dumps(sse)}\n\n"
                    elif isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text = block.get("text", "")
                                if text:
                                    full_text += text
                                    sse = {
                                        "type": "response.output_text.delta",
                                        "item_id": msg_id,
                                        "output_index": 0,
                                        "content_index": 0,
                                        "delta": text,
                                    }
                                    yield f"data: {json.dumps(sse)}\n\n"

            # Tool events — silent. Claude's text before/after tool calls
            # naturally explains what it's doing. No need to spam the UI.

    except Exception as e:
        logger.error(f"Stream error: {e}", exc_info=True)
        error_msg = f"\n\nError: {str(e)}"
        full_text += error_msg
        sse = {
            "type": "response.output_text.delta",
            "item_id": msg_id,
            "output_index": 0,
            "content_index": 0,
            "delta": error_msg,
        }
        yield f"data: {json.dumps(sse)}\n\n"

    # Signal completion
    item = {
        "type": "message",
        "id": msg_id,
        "role": "assistant",
        "content": [{"type": "output_text", "text": full_text}],
        "status": "completed",
    }
    yield f"data: {json.dumps({'type': 'response.output_item.done', 'item': item, 'output_index': 0})}\n\n"
    yield f"data: {json.dumps({'type': 'response.completed', 'response': {'id': resp_id, 'output': [item], 'status': 'completed'}})}\n\n"
