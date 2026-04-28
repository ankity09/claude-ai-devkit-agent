"""
Thread persistence — stores conversations in Lakebase (PostgreSQL).

Uses AsyncLakebasePool from databricks_ai_bridge — the same connection
mechanism as the reference app (mfg-epl-lakebase-ai-memory).
Handles OAuth token generation and refresh automatically.
"""

import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

SCHEMA_NAME = os.getenv("AGENT_THREAD_SCHEMA", "agent_threads")

# Lakebase connection config (same env vars as the rest of the app)
LAKEBASE_ENDPOINT = os.getenv("LAKEBASE_AUTOSCALING_ENDPOINT") or None
LAKEBASE_PROJECT = os.getenv("LAKEBASE_AUTOSCALING_PROJECT") or None
LAKEBASE_BRANCH = os.getenv("LAKEBASE_AUTOSCALING_BRANCH") or None
LAKEBASE_INSTANCE_NAME = os.getenv("LAKEBASE_INSTANCE_NAME") or None

_schema_initialized = False
_pool = None
_pool_lock = asyncio.Lock()


async def _get_pool():
    """Get or create the shared async Lakebase connection pool."""
    global _pool
    if _pool is not None:
        return _pool

    async with _pool_lock:
        if _pool is not None:  # double-check after acquiring lock
            return _pool

        if not (LAKEBASE_ENDPOINT or LAKEBASE_INSTANCE_NAME or (LAKEBASE_PROJECT and LAKEBASE_BRANCH)):
            logger.warning("No Lakebase config — thread persistence disabled")
            return None

        try:
            from databricks_ai_bridge.lakebase import AsyncLakebasePool

            _pool = AsyncLakebasePool(
                instance_name=LAKEBASE_INSTANCE_NAME,
                autoscaling_endpoint=LAKEBASE_ENDPOINT,
                project=LAKEBASE_PROJECT if not LAKEBASE_ENDPOINT else None,
                branch=LAKEBASE_BRANCH if not LAKEBASE_ENDPOINT else None,
            )
            await _pool.open()
            logger.info("Lakebase pool created for thread persistence")
            return _pool

        except Exception as e:
            logger.error(f"Failed to create Lakebase pool: {e}")
            return None


@asynccontextmanager
async def _get_conn():
    """Get an async psycopg connection from the Lakebase pool."""
    pool = await _get_pool()
    if pool is None:
        yield None
        return

    conn = None
    try:
        conn = await pool.pool.getconn()
        await conn.set_autocommit(True)
        yield conn
    except Exception as e:
        logger.error(f"Lakebase connection error: {type(e).__name__}: {e}", exc_info=True)
        yield None
    finally:
        if conn is not None:
            try:
                await pool.pool.putconn(conn)
            except Exception:
                pass


async def _ensure_schema():
    """Create schema and tables if they don't exist."""
    global _schema_initialized
    if _schema_initialized:
        return

    async with _get_conn() as conn:
        if conn is None:
            return

        ddl = [
            f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_NAME}",
            f"""CREATE TABLE IF NOT EXISTS {SCHEMA_NAME}.threads (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'New chat',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                pinned BOOLEAN NOT NULL DEFAULT FALSE
            )""",
            f"""CREATE TABLE IF NOT EXISTS {SCHEMA_NAME}.messages (
                id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )""",
            f"""CREATE INDEX IF NOT EXISTS idx_threads_user
                ON {SCHEMA_NAME}.threads(user_id, updated_at DESC)""",
            f"""CREATE INDEX IF NOT EXISTS idx_messages_thread
                ON {SCHEMA_NAME}.messages(thread_id, created_at ASC)""",
        ]

        for stmt in ddl:
            try:
                await conn.execute(stmt)
            except Exception as e:
                logger.warning(f"DDL statement skipped: {e}")

        _schema_initialized = True
        logger.info(f"Thread tables ensured in {SCHEMA_NAME}")


async def list_threads(user_id: str) -> list[dict]:
    """List all threads for a user, most recent first."""
    await _ensure_schema()

    async with _get_conn() as conn:
        if conn is None:
            return []

        try:
            cur = await conn.execute(
                f"""SELECT id, title, created_at, updated_at, pinned
                    FROM {SCHEMA_NAME}.threads
                    WHERE user_id = %s
                    ORDER BY pinned DESC, updated_at DESC
                    LIMIT 50""",
                (user_id,),
            )
            rows = await cur.fetchall()
            return [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                    "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
                    "pinned": r["pinned"],
                }
                for r in rows
            ]
        except Exception as e:
            logger.error(f"Failed to list threads: {type(e).__name__}: {e}", exc_info=True)
            return []


async def create_thread(user_id: str, title: str = "New chat") -> dict:
    """Create a new thread."""
    await _ensure_schema()
    thread_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    async with _get_conn() as conn:
        if conn:
            try:
                await conn.execute(
                    f"""INSERT INTO {SCHEMA_NAME}.threads (id, user_id, title, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s)""",
                    (thread_id, user_id, title, now, now),
                )
                logger.info(f"Thread created: {thread_id}")
            except Exception as e:
                logger.error(f"Failed to create thread: {e}")

    return {
        "id": thread_id,
        "user_id": user_id,
        "title": title,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "pinned": False,
    }


async def update_thread_title(thread_id: str, title: str, user_id: str = ""):
    """Update a thread's title. If user_id is provided, only update if the user owns the thread."""
    async with _get_conn() as conn:
        if conn:
            try:
                if user_id:
                    await conn.execute(
                        f"UPDATE {SCHEMA_NAME}.threads SET title = %s, updated_at = NOW() WHERE id = %s AND user_id = %s",
                        (title, thread_id, user_id),
                    )
                else:
                    await conn.execute(
                        f"UPDATE {SCHEMA_NAME}.threads SET title = %s, updated_at = NOW() WHERE id = %s",
                        (title, thread_id),
                    )
            except Exception as e:
                logger.error(f"Failed to update thread title: {e}")


async def save_message(thread_id: str, role: str, content: str, user_id: str = ""):
    """Save a message to a thread. If user_id is provided, verify thread ownership first."""
    msg_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    async with _get_conn() as conn:
        if conn:
            try:
                # Verify thread ownership if user_id is provided
                if user_id:
                    cur = await conn.execute(
                        f"SELECT id FROM {SCHEMA_NAME}.threads WHERE id = %s AND user_id = %s",
                        (thread_id, user_id),
                    )
                    row = await cur.fetchone()
                    if not row:
                        logger.warning(f"Thread ownership check failed: thread={thread_id}, user={user_id}")
                        return

                await conn.execute(
                    f"""INSERT INTO {SCHEMA_NAME}.messages (id, thread_id, role, content, created_at)
                        VALUES (%s, %s, %s, %s, %s)""",
                    (msg_id, thread_id, role, content, now),
                )
                await conn.execute(
                    f"UPDATE {SCHEMA_NAME}.threads SET updated_at = %s WHERE id = %s",
                    (now, thread_id),
                )
            except Exception as e:
                logger.error(f"Failed to save message: {e}")


async def get_messages(thread_id: str, user_id: str = "") -> list[dict]:
    """Get all messages in a thread. If user_id is provided, verify thread ownership."""
    async with _get_conn() as conn:
        if conn is None:
            return []

        try:
            if user_id:
                cur = await conn.execute(
                    f"""SELECT m.id, m.role, m.content, m.created_at
                        FROM {SCHEMA_NAME}.messages m
                        JOIN {SCHEMA_NAME}.threads t ON t.id = m.thread_id
                        WHERE m.thread_id = %s AND t.user_id = %s
                        ORDER BY m.created_at ASC""",
                    (thread_id, user_id),
                )
            else:
                cur = await conn.execute(
                    f"""SELECT id, role, content, created_at
                        FROM {SCHEMA_NAME}.messages
                        WHERE thread_id = %s
                        ORDER BY created_at ASC""",
                    (thread_id,),
                )
            rows = await cur.fetchall()
            return [
                {
                    "id": r["id"],
                    "role": r["role"],
                    "content": r["content"],
                    "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                }
                for r in rows
            ]
        except Exception as e:
            logger.error(f"Failed to get messages: {e}")
            return []
