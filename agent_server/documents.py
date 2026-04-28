"""
Document processing pipeline for PDF upload + Q&A.

Pipeline: Upload to UC Volume → ai_parse_document + chunk + insert ALL IN SQL
No document content touches Python memory — everything stays on the warehouse.
"""

import asyncio
import logging
import os
import re
import sys
import uuid
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_SAFE_ID = re.compile(r'^[a-zA-Z0-9_.@-]+$')

def _sql_safe(val: str) -> str:
    """Sanitize a value for SQL interpolation. Rejects dangerous characters."""
    if not val or not _SAFE_ID.match(val):
        return val.replace("'", "''").replace("\\", "\\\\")
    return val

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE)

_auth_lock = asyncio.Lock()

_packages_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "packages")
if _packages_dir not in sys.path:
    sys.path.insert(0, _packages_dir)

from databricks_tools_core.auth import set_databricks_auth, clear_databricks_auth
from databricks_tools_core.sql import execute_sql as core_execute_sql

WORKSPACE_HOST = os.environ.get("DATABRICKS_HOST", "")
CATALOG = os.environ.get("DOCS_CATALOG", "ankit_yadav")
SCHEMA = "agent_docs"
VOLUME = "documents"
CHUNKS_TABLE = f"{CATALOG}.{SCHEMA}.document_chunks"
VS_ENDPOINT = os.environ.get("VS_ENDPOINT_NAME", "test-endpoint")
VS_INDEX = f"{CATALOG}.{SCHEMA}.document_chunks_index"

CHUNK_SIZE_CHARS = 2000
CHUNK_OVERLAP_CHARS = 200


async def ensure_infrastructure(user_token: str):
    """Create schema, volume, and chunks table if they don't exist."""
    async with _auth_lock:
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            ddl = [
                f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}",
                f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.{VOLUME}",
                f"""CREATE TABLE IF NOT EXISTS {CHUNKS_TABLE} (
                    chunk_id STRING,
                    doc_id STRING,
                    user_id STRING,
                    filename STRING,
                    page_num INT,
                    chunk_index INT,
                    text STRING,
                    upload_date TIMESTAMP
                ) TBLPROPERTIES (delta.enableChangeDataFeed = true)""",
            ]
            for stmt in ddl:
                try:
                    await asyncio.to_thread(core_execute_sql, sql_query=stmt)
                except Exception as e:
                    logger.warning(f"DDL statement failed (may already exist): {e}")
            logger.info("Document infrastructure ensured")
        finally:
            clear_databricks_auth()


async def upload_and_process(
    file_content: bytes,
    filename: str,
    user_id: str,
    user_token: str,
) -> dict:
    """
    Upload PDF → parse + chunk + insert ALL IN SQL on the warehouse.
    Python only handles the initial file upload. No document text in Python memory.
    """
    doc_id = str(uuid.uuid4())

    await ensure_infrastructure(user_token)

    safe_user_id = _sql_safe(user_id)
    safe_doc_id = _sql_safe(doc_id)

    async with _auth_lock:
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            # 1. Upload PDF to UC Volume
            volume_path = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}/{safe_user_id}"
            file_path = f"{volume_path}/{doc_id}.pdf"

            from databricks_tools_core.unity_catalog import create_volume_directory, upload_to_volume
            try:
                await asyncio.to_thread(create_volume_directory, volume_path=volume_path)
            except Exception:
                pass

            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(file_content)
                tmp_path = tmp.name

            try:
                await asyncio.to_thread(
                    upload_to_volume, local_path=tmp_path, volume_path=file_path
                )
            finally:
                os.unlink(tmp_path)

            # Free the file content from memory immediately
            del file_content
            logger.info(f"PDF uploaded to {file_path}")

            # 2. Parse + chunk + insert ALL IN ONE SQL STATEMENT
            # This runs entirely on the warehouse — zero document text in Python
            safe_filename = filename.replace("'", "''").replace("\\", "\\\\")
            pipeline_sql = f"""
                INSERT INTO {CHUNKS_TABLE}
                WITH parsed AS (
                    SELECT concat_ws(
                        '\\n\\n',
                        transform(
                            from_json(
                                to_json(ai_parse_document(content):document.elements),
                                'ARRAY<STRUCT<content:STRING>>'
                            ),
                            e -> e.content
                        )
                    ) AS full_text
                    FROM read_files('{file_path}', format => 'binaryFile')
                ),
                chunks AS (
                    SELECT
                        pos as chunk_index,
                        substring(full_text, 1 + pos * {CHUNK_SIZE_CHARS - CHUNK_OVERLAP_CHARS}, {CHUNK_SIZE_CHARS}) as chunk_text
                    FROM parsed
                    LATERAL VIEW posexplode(
                        sequence(0, CAST(ceil(length(full_text) / {CHUNK_SIZE_CHARS - CHUNK_OVERLAP_CHARS}) AS INT))
                    ) t AS pos, val
                    WHERE length(substring(full_text, 1 + pos * {CHUNK_SIZE_CHARS - CHUNK_OVERLAP_CHARS}, {CHUNK_SIZE_CHARS})) > 0
                )
                SELECT
                    concat('{safe_doc_id}', '_', CAST(chunk_index AS STRING)) as chunk_id,
                    '{safe_doc_id}' as doc_id,
                    '{safe_user_id}' as user_id,
                    '{safe_filename}' as filename,
                    0 as page_num,
                    chunk_index,
                    chunk_text as text,
                    current_timestamp() as upload_date
                FROM chunks
            """

            rows = await asyncio.to_thread(core_execute_sql, sql_query=pipeline_sql)
            logger.info(f"Document {filename} processed and stored (doc_id={doc_id})")

            # Get chunk count
            count_rows = await asyncio.to_thread(
                core_execute_sql,
                sql_query=f"SELECT COUNT(*) as cnt FROM {CHUNKS_TABLE} WHERE doc_id = '{safe_doc_id}'",
            )
            num_chunks = count_rows[0]["cnt"] if count_rows else 0

            return {
                "doc_id": doc_id,
                "filename": filename,
                "num_chunks": num_chunks,
            }

        except Exception as e:
            logger.error(f"Document processing failed: {e}", exc_info=True)
            return {"doc_id": doc_id, "error": str(e)}
        finally:
            clear_databricks_auth()


async def list_documents(user_id: str, user_token: str) -> list[dict]:
    """List all documents for a user."""
    safe_user_id = _sql_safe(user_id)
    async with _auth_lock:
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            rows = await asyncio.to_thread(
                core_execute_sql,
                sql_query=f"""SELECT doc_id, filename, COUNT(*) as num_chunks,
                             MIN(upload_date) as uploaded
                      FROM {CHUNKS_TABLE}
                      WHERE user_id = '{safe_user_id}'
                      GROUP BY doc_id, filename
                      ORDER BY MIN(upload_date) DESC""",
            )
            return [
                {
                    "doc_id": r["doc_id"],
                    "filename": r["filename"],
                    "num_chunks": r["num_chunks"],
                    "uploaded": str(r["uploaded"]),
                }
                for r in rows
            ]
        except Exception as e:
            logger.error(f"Failed to list documents: {e}")
            return []
        finally:
            clear_databricks_auth()


async def delete_document(doc_id: str, user_id: str, user_token: str):
    """Delete a document and its chunks."""
    if not _UUID_RE.match(doc_id):
        logger.error(f"Invalid doc_id format: {doc_id}")
        return
    safe_doc_id = _sql_safe(doc_id)
    safe_user_id = _sql_safe(user_id)
    async with _auth_lock:
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            await asyncio.to_thread(
                core_execute_sql,
                sql_query=f"DELETE FROM {CHUNKS_TABLE} WHERE doc_id = '{safe_doc_id}' AND user_id = '{safe_user_id}'",
            )
            logger.info(f"Deleted document {doc_id}")
        except Exception as e:
            logger.error(f"Failed to delete document: {e}")
        finally:
            clear_databricks_auth()


async def search_documents_by_query(
    query: str, user_id: str, user_token: str, top_k: int = 5
) -> list[dict]:
    """Search documents. Uses VS index if available, falls back to SQL keyword search."""
    safe_user_id = _sql_safe(user_id)
    async with _auth_lock:
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            # Try Vector Search first
            try:
                from databricks_tools_core.vector_search import query_index
                results = await asyncio.to_thread(
                    query_index,
                    index_name=VS_INDEX,
                    query_text=query,
                    columns=["chunk_id", "doc_id", "filename", "page_num", "text"],
                    filters={"user_id": user_id},
                    num_results=top_k,
                )
                if results:
                    return results
            except Exception as vs_err:
                logger.debug(f"Vector Search not available: {vs_err}")

            # Fallback: SQL keyword search
            words = [w.replace("'", "''").replace("\\", "\\\\") for w in query.split()[:5] if len(w) > 2]
            if not words:
                return []
            conditions = " OR ".join([f"LOWER(text) LIKE '%{w.lower()}%'" for w in words])
            rows = await asyncio.to_thread(
                core_execute_sql,
                sql_query=f"""SELECT chunk_id, doc_id, filename, page_num, text
                      FROM {CHUNKS_TABLE}
                      WHERE user_id = '{safe_user_id}' AND ({conditions})
                      LIMIT {top_k}""",
            )
            return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Document search failed: {e}")
            return []
        finally:
            clear_databricks_auth()
