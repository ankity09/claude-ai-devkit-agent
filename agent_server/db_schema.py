"""
Async database schema management for the Claude agent's custom tables.

Uses AsyncLakebasePool from databricks_ai_bridge for async Postgres connections.
Tables: users, conversations, conversation_events, knowledge_memories.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from databricks_ai_bridge.lakebase import AsyncLakebasePool

logger = logging.getLogger(__name__)

# Custom tables live in a dedicated schema to avoid collisions with checkpoint tables.
SCHEMA_NAME = os.getenv("AGENT_SCHEMA", "claude_agent")

# Lakebase connection config — endpoint path skips list_endpoints API call
LAKEBASE_INSTANCE_NAME = os.getenv("LAKEBASE_INSTANCE_NAME") or None
LAKEBASE_PROJECT = os.getenv("LAKEBASE_AUTOSCALING_PROJECT") or None
LAKEBASE_BRANCH = os.getenv("LAKEBASE_AUTOSCALING_BRANCH") or None
LAKEBASE_ENDPOINT = os.getenv("LAKEBASE_AUTOSCALING_ENDPOINT") or None

_schema_initialized = False
_pool: Optional[AsyncLakebasePool] = None
_pool_lock = asyncio.Lock()


async def _get_pool() -> AsyncLakebasePool:
    """Get or create the shared async Lakebase connection pool."""
    global _pool
    if _pool is not None:
        return _pool

    async with _pool_lock:
        if _pool is not None:  # double-check after acquiring lock
            return _pool
        _pool = AsyncLakebasePool(
            instance_name=LAKEBASE_INSTANCE_NAME,
            autoscaling_endpoint=LAKEBASE_ENDPOINT,
            project=LAKEBASE_PROJECT if not LAKEBASE_ENDPOINT else None,
            branch=LAKEBASE_BRANCH if not LAKEBASE_ENDPOINT else None,
        )
        await _pool.open()
        return _pool


@asynccontextmanager
async def get_async_connection():
    """Get an async psycopg connection with the agent schema on search_path."""
    pool = await _get_pool()
    async with pool.pool.connection() as conn:
        await conn.execute(f"SET search_path TO {SCHEMA_NAME}, public")
        yield conn


async def ensure_schema():
    """Create custom tables if they don't exist. Idempotent.

    DDL statements may fail if the SP lacks CREATE privilege — the admin grant
    script pre-creates all schemas/tables/indexes in production, so these are
    effectively no-ops there. Each statement runs in its own try/except so
    permission errors don't block the SP from using existing tables.
    """
    global _schema_initialized
    if _schema_initialized:
        return

    async with get_async_connection() as conn:
        ddl_statements = [
            f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_NAME}",
            # --- users (generic replacement for technicians) ---
            """CREATE TABLE IF NOT EXISTS users (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                external_id VARCHAR(255) UNIQUE NOT NULL,
                display_name VARCHAR(255),
                metadata JSONB DEFAULT '{}'::jsonb,
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            )""",
            # --- conversations (generic replacement for work_orders) ---
            """CREATE TABLE IF NOT EXISTS conversations (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id UUID REFERENCES users(id),
                agent_id VARCHAR(100) DEFAULT 'claude-agent',
                topic VARCHAR(255),
                status VARCHAR(50) DEFAULT 'active',
                summary TEXT,
                max_tokens INTEGER DEFAULT 8000,
                created_at TIMESTAMP DEFAULT NOW(),
                ended_at TIMESTAMP
            )""",
            # --- conversation_events (generic replacement for work_order_events) ---
            """CREATE TABLE IF NOT EXISTS conversation_events (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                conversation_id UUID REFERENCES conversations(id),
                role VARCHAR(20) NOT NULL,
                content TEXT NOT NULL,
                user_id VARCHAR(255),
                token_count INTEGER DEFAULT 0,
                is_compacted BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT NOW()
            )""",
            "ALTER TABLE conversation_events ADD COLUMN IF NOT EXISTS user_id VARCHAR(255)",
            # --- pgvector extension ---
            "CREATE EXTENSION IF NOT EXISTS vector",
            # --- knowledge_memories (generic replacement for maintenance_knowledge) ---
            """CREATE TABLE IF NOT EXISTS knowledge_memories (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id UUID REFERENCES users(id),
                content TEXT NOT NULL,
                memory_type VARCHAR(50) NOT NULL,
                tags JSONB DEFAULT '[]'::jsonb,
                importance FLOAT DEFAULT 0.5,
                embedding vector(1024),
                source_conversation_id UUID,
                is_active BOOLEAN DEFAULT TRUE,
                access_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            )""",
            # --- Indexes ---
            "CREATE INDEX IF NOT EXISTS idx_events_conversation ON conversation_events(conversation_id)",
            "CREATE INDEX IF NOT EXISTS idx_events_not_compacted ON conversation_events(conversation_id) WHERE is_compacted = FALSE",
            "CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_conversations_status ON conversations(status)",
            "CREATE INDEX IF NOT EXISTS idx_knowledge_user ON knowledge_memories(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_knowledge_type ON knowledge_memories(memory_type)",
            "CREATE INDEX IF NOT EXISTS idx_knowledge_active ON knowledge_memories(is_active) WHERE is_active = TRUE",
            # HNSW index for faster approximate nearest neighbor search
            "CREATE INDEX IF NOT EXISTS idx_knowledge_embedding_hnsw ON knowledge_memories USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)",
        ]

        critical_ok = True
        for sql in ddl_statements:
            try:
                await conn.execute(sql)
            except Exception as e:
                if "permission denied" in str(e).lower() or "must be owner" in str(e).lower():
                    logger.debug(f"DDL skipped (expected for SP): {e}")
                    await conn.rollback()
                elif 'knowledge_memories' in sql or 'vector' in str(sql).lower():
                    critical_ok = False
                    logger.error(f"Critical DDL failed: {e}")
                    await conn.rollback()
                else:
                    raise

    _schema_initialized = critical_ok
    if critical_ok:
        logger.info("Claude agent custom schema initialized")
    else:
        logger.error("Schema initialization incomplete — critical DDL failed")


async def get_or_create_user(external_id: str) -> Dict[str, Any]:
    """Get existing user or create a new one."""
    async with get_async_connection() as conn:
        row = await (
            await conn.execute(
                "SELECT * FROM users WHERE external_id = %s",
                (external_id,),
            )
        ).fetchone()

        if row:
            return dict(row)

        row = await (
            await conn.execute(
                "INSERT INTO users (external_id, display_name) "
                "VALUES (%s, %s) RETURNING *",
                (external_id, external_id),
            )
        ).fetchone()
        return dict(row)


async def create_conversation(
    user_id: str,
    conversation_id: Optional[str] = None,
    topic: Optional[str] = None,
    max_tokens: int = 8000,
) -> Dict[str, Any]:
    """Create a new conversation session.

    If conversation_id is provided, use it as the primary key (e.g. frontend
    conversation UUID) instead of generating a new one.
    """
    async with get_async_connection() as conn:
        if conversation_id:
            row = await (
                await conn.execute(
                    "INSERT INTO conversations (id, user_id, agent_id, topic, max_tokens) "
                    "VALUES (%s::uuid, %s, 'claude-agent', %s, %s) RETURNING *",
                    (conversation_id, user_id, topic, max_tokens),
                )
            ).fetchone()
        else:
            row = await (
                await conn.execute(
                    "INSERT INTO conversations (user_id, agent_id, topic, max_tokens) "
                    "VALUES (%s, 'claude-agent', %s, %s) RETURNING *",
                    (user_id, topic, max_tokens),
                )
            ).fetchone()
        return dict(row)


async def get_conversation(conversation_id: str) -> Optional[Dict[str, Any]]:
    """Get a conversation by ID."""
    async with get_async_connection() as conn:
        row = await (
            await conn.execute(
                "SELECT * FROM conversations WHERE id = %s",
                (conversation_id,),
            )
        ).fetchone()
        return dict(row) if row else None


async def log_event(
    conversation_id: str,
    role: str,
    content: str,
    token_count: int = 0,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Log a message event to conversation_events."""
    async with get_async_connection() as conn:
        row = await (
            await conn.execute(
                "INSERT INTO conversation_events (conversation_id, role, content, token_count, user_id) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING *",
                (conversation_id, role, content, token_count, user_id),
            )
        ).fetchone()
        return dict(row)


async def get_conversation_token_count(conversation_id: str) -> int:
    """Sum token_count for non-compacted events in a conversation."""
    async with get_async_connection() as conn:
        row = await (
            await conn.execute(
                "SELECT COALESCE(SUM(token_count), 0) as total_tokens "
                "FROM conversation_events "
                "WHERE conversation_id = %s AND is_compacted = FALSE",
                (conversation_id,),
            )
        ).fetchone()
        return row["total_tokens"]


async def get_events(conversation_id: str, include_compacted: bool = False) -> list:
    """Get events for a conversation, optionally including compacted ones."""
    async with get_async_connection() as conn:
        where = "WHERE conversation_id = %s"
        if not include_compacted:
            where += " AND is_compacted = FALSE"

        rows = await (
            await conn.execute(
                f"SELECT * FROM conversation_events {where} ORDER BY created_at",
                (conversation_id,),
            )
        ).fetchall()
        return [dict(r) for r in rows]
