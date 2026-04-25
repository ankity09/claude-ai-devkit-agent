"""
LangChain @tool wrappers for memory operations.

Provides tools for:
- Searching long-term knowledge (hybrid retrieval)
- Saving memories from conversations
- GDPR controls: view, delete, export (Art. 15, 17, 20)

User isolation: _authenticated_user_id is set per-request by the agent runner.
Memory tools use this instead of trusting a user_id parameter from Claude.
"""

import json
import logging
from contextvars import ContextVar
from typing import Optional

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# Per-request authenticated user identity — set by agent.py before tool execution
_authenticated_user_id: ContextVar[str] = ContextVar("_authenticated_user_id", default="")


def set_memory_user(user_id: str):
    """Set the authenticated user ID for memory operations in this request."""
    _authenticated_user_id.set(user_id)


async def _resolve_user(user_id_hint: str = "anonymous"):
    """Resolve user UUID from authenticated context. Falls back to hint if no context."""
    # Prefer the authenticated user from request context
    auth_user = _authenticated_user_id.get("")
    effective_id = auth_user if auth_user else user_id_hint
    if not effective_id or effective_id == "anonymous":
        logger.warning("Memory operation with no authenticated user — using 'anonymous'")
    try:
        from agent_server.db_schema import get_or_create_user
        user = await get_or_create_user(effective_id)
        return str(user["id"]), effective_id
    except Exception as e:
        logger.warning(f"Could not resolve user for '{effective_id}': {e}")
        return None, effective_id


@tool
async def search_memory(
    query: str,
    user_id: str = "anonymous",
    limit: int = 5,
) -> str:
    """Search long-term knowledge for relevant information.

    Use this tool when you need to recall past experiences, known facts,
    user preferences, procedures, or contextual information from previous
    conversations.

    Args:
        query: What to search for (e.g., "deployment preferences", "project goals")
        user_id: The user's ID (default: anonymous)
        limit: Maximum number of memories to return (default 5)
    """
    uid, _ = await _resolve_user(user_id)
    if not uid:
        return "No knowledge available yet."

    try:
        from agent_server.memory import format_memories_for_prompt, retrieve_memories_hybrid
        memories = await retrieve_memories_hybrid(
            user_id=uid, query=query, limit=limit,
        )
        if not memories:
            return "No relevant knowledge found for this query."
        return format_memories_for_prompt(memories)
    except Exception as e:
        logger.error(f"Memory retrieval error for user={uid} query='{query}': {e}")
        return f"Memory search failed: {str(e)[:200]}"


@tool
async def save_memory(
    content: str,
    memory_type: str = "fact",
    user_id: str = "anonymous",
) -> str:
    """Save a piece of knowledge to long-term memory.

    Use this tool to explicitly store important information for future reference.
    The memory is deduplicated against existing knowledge — if similar content
    already exists, it will be consolidated rather than duplicated.

    Args:
        content: The knowledge to store (one clear statement)
        memory_type: One of: fact, preference, procedure, context, insight
        user_id: The user's ID
    """
    uid, _ = await _resolve_user(user_id)
    if not uid:
        return "Cannot save memory: user context not available."

    valid_types = {"fact", "preference", "procedure", "context", "insight"}
    if memory_type not in valid_types:
        memory_type = "fact"

    try:
        from agent_server.memory import find_similar_memories, consolidate_memory, store_memory

        # Check for duplicates first
        similar = await find_similar_memories(uid, content, threshold=0.85)
        if similar:
            await consolidate_memory(uid, content, str(similar[0]["id"]))
            return "Memory consolidated with existing similar knowledge."
        else:
            mem_id = await store_memory(
                user_id=uid,
                content=content,
                memory_type=memory_type,
                importance=0.5,
            )
            return f"Memory saved (id: {mem_id}, type: {memory_type})."
    except Exception as e:
        logger.error(f"Memory save error for user={uid}: {e}")
        return f"Failed to save memory: {str(e)[:200]}"


@tool
async def list_my_memories(user_id: str = "anonymous") -> str:
    """View all stored memories for the current user (GDPR Art. 15 — right of access).

    Use this when a user asks to see what data is stored about them.

    Args:
        user_id: The user's ID
    """
    from agent_server.db_schema import get_async_connection, get_or_create_user

    try:
        user = await get_or_create_user(user_id)
    except Exception as e:
        return f"Could not resolve user '{user_id}': {e}"

    async with get_async_connection() as conn:
        rows = await (
            await conn.execute(
                """
                SELECT id, content, memory_type, tags, importance,
                       access_count, created_at
                FROM knowledge_memories
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY created_at DESC
                """,
                (str(user["id"]),),
            )
        ).fetchall()
        memories = [dict(r) for r in rows]

    if not memories:
        return f"No stored memories found for user '{user_id}'."

    lines = [f"Found {len(memories)} memories for '{user_id}':\n"]
    for m in memories:
        lines.append(
            f"- ID: {m['id']} | Type: {m['memory_type']} | "
            f"Importance: {m['importance']:.1f}\n  {m['content']}"
        )
    return "\n".join(lines)


@tool
async def delete_my_memories(
    user_id: str = "anonymous",
    memory_id: Optional[str] = None,
    delete_all: bool = False,
) -> str:
    """Delete stored memories for the current user (GDPR Art. 17 — right to erasure).

    Performs a soft-delete (sets is_active=FALSE) so data can be audited.

    Args:
        user_id: The user's ID
        memory_id: Specific memory ID to delete (optional)
        delete_all: If True, delete all memories for this user
    """
    from agent_server.db_schema import get_async_connection, get_or_create_user

    try:
        user = await get_or_create_user(user_id)
    except Exception as e:
        return f"Could not resolve user '{user_id}': {e}"

    uid = str(user["id"])

    async with get_async_connection() as conn:
        if delete_all:
            result = await conn.execute(
                """
                UPDATE knowledge_memories
                SET is_active = FALSE, updated_at = NOW()
                WHERE user_id = %s AND is_active = TRUE
                """,
                (uid,),
            )
            count = result.rowcount
            logger.info(f"GDPR delete_all: {count} memories for user {user_id}")
            return f"Deleted all {count} memories for user '{user_id}'."
        elif memory_id:
            result = await conn.execute(
                """
                UPDATE knowledge_memories
                SET is_active = FALSE, updated_at = NOW()
                WHERE user_id = %s AND id = %s
                """,
                (uid, memory_id),
            )
            if result.rowcount > 0:
                logger.info(f"GDPR delete: memory {memory_id} for user {user_id}")
                return f"Memory {memory_id} deleted for user '{user_id}'."
            return f"Memory {memory_id} not found or already deleted."
        else:
            return "Please specify either a memory_id to delete or set delete_all=True."


@tool
async def export_my_memories(user_id: str = "anonymous") -> str:
    """Export all stored data for a user in portable JSON format (GDPR Art. 20 — data portability).

    Args:
        user_id: The user's ID
    """
    from agent_server.db_schema import get_async_connection, get_or_create_user
    from datetime import datetime

    try:
        user = await get_or_create_user(user_id)
    except Exception as e:
        return json.dumps({"error": f"Could not resolve user '{user_id}': {str(e)}"})

    async with get_async_connection() as conn:
        rows = await (
            await conn.execute(
                """
                SELECT id, content, memory_type, tags, importance,
                       access_count, created_at
                FROM knowledge_memories
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY created_at DESC
                """,
                (str(user["id"]),),
            )
        ).fetchall()
        memories = [dict(r) for r in rows]

    export = {
        "user_id": user_id,
        "export_date": datetime.now().isoformat(),
        "total_memories": len(memories),
        "memories": [
            {
                "id": str(m["id"]),
                "content": m["content"],
                "memory_type": m["memory_type"],
                "tags": m["tags"],
                "importance": m["importance"],
                "access_count": m["access_count"],
                "created_at": m["created_at"].isoformat() if m["created_at"] else None,
            }
            for m in memories
        ],
    }
    return json.dumps(export, indent=2, default=str)
