"""
Document processing pipeline for PDF upload + Q&A.

Pipeline: Upload to UC Volume → ai_parse_document → chunk → Delta table → Vector Search
All operations use user's token for UC enforcement.
"""

import asyncio
import hashlib
import logging
import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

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
VS_ENDPOINT = os.environ.get("VS_ENDPOINT_NAME", "agent-docs-vs-endpoint")
VS_INDEX = f"{CATALOG}.{SCHEMA}.document_chunks_index"
EMBEDDING_MODEL = os.environ.get("EMBEDDING_ENDPOINT", "databricks-gte-large-en")

CHUNK_SIZE = 500  # tokens (approx chars / 4)
CHUNK_OVERLAP = 50


async def ensure_infrastructure(user_token: str):
    """Create schema, volume, and chunks table if they don't exist."""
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
            )""",
        ]
        for stmt in ddl:
            await asyncio.to_thread(core_execute_sql, sql_query=stmt)
        logger.info("Document infrastructure ensured")
    finally:
        clear_databricks_auth()


def _chunk_text(text: str, chunk_size: int = 2000, overlap: int = 200) -> list[dict]:
    """Split text into overlapping chunks. Sizes in characters (~500 tokens)."""
    chunks = []
    start = 0
    idx = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        # Try to break at sentence boundary
        if end < len(text):
            for sep in ['. ', '.\n', '\n\n', '\n', ' ']:
                last = text[start:end].rfind(sep)
                if last > chunk_size // 2:
                    end = start + last + len(sep)
                    break
        chunks.append({"chunk_index": idx, "text": text[start:end].strip()})
        start = end - overlap
        idx += 1
    return chunks


async def upload_and_process(
    file_content: bytes,
    filename: str,
    user_id: str,
    user_token: str,
) -> dict:
    """
    Full pipeline: upload PDF → parse → chunk → store in Delta → trigger VS index.
    Returns: {doc_id, filename, num_chunks, num_pages}
    """
    doc_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    await ensure_infrastructure(user_token)

    set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
    try:
        # 1. Upload PDF to UC Volume
        volume_path = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}/{user_id}"
        file_path = f"{volume_path}/{doc_id}_{filename}"

        from databricks_tools_core.unity_catalog import create_volume_directory, upload_to_volume
        try:
            await asyncio.to_thread(create_volume_directory, volume_path=volume_path)
        except Exception:
            pass  # Directory may already exist

        # Write file to temp location then upload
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

        logger.info(f"PDF uploaded to {file_path}")

        # 2. Parse with ai_parse_document
        parse_sql = f"SELECT ai_parse_document('{file_path}', 'pdf') as parsed"
        rows = await asyncio.to_thread(core_execute_sql, sql_query=parse_sql)

        if not rows or not rows[0].get("parsed"):
            return {"doc_id": doc_id, "error": "Failed to parse PDF"}

        parsed_text = rows[0]["parsed"]
        logger.info(f"Parsed {len(parsed_text)} chars from {filename}")

        # 3. Chunk the text
        chunks = _chunk_text(parsed_text)

        # 4. Insert chunks into Delta table
        for chunk in chunks:
            chunk_id = f"{doc_id}_{chunk['chunk_index']}"
            insert_sql = f"""INSERT INTO {CHUNKS_TABLE}
                VALUES ('{chunk_id}', '{doc_id}', '{user_id}',
                        '{filename.replace("'", "''")}', 0, {chunk['chunk_index']},
                        '{chunk["text"].replace("'", "''")}',
                        TIMESTAMP '{now.strftime("%Y-%m-%d %H:%M:%S")}')"""
            await asyncio.to_thread(core_execute_sql, sql_query=insert_sql)

        logger.info(f"Stored {len(chunks)} chunks for {filename}")

        return {
            "doc_id": doc_id,
            "filename": filename,
            "num_chunks": len(chunks),
            "chars_parsed": len(parsed_text),
        }

    except Exception as e:
        logger.error(f"Document processing failed: {e}", exc_info=True)
        return {"doc_id": doc_id, "error": str(e)}
    finally:
        clear_databricks_auth()


async def list_documents(user_id: str, user_token: str) -> list[dict]:
    """List all documents for a user."""
    set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
    try:
        rows = await asyncio.to_thread(
            core_execute_sql,
            sql_query=f"""SELECT doc_id, filename, COUNT(*) as num_chunks,
                         MIN(upload_date) as uploaded
                  FROM {CHUNKS_TABLE}
                  WHERE user_id = '{user_id}'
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
    set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
    try:
        await asyncio.to_thread(
            core_execute_sql,
            sql_query=f"DELETE FROM {CHUNKS_TABLE} WHERE doc_id = '{doc_id}' AND user_id = '{user_id}'",
        )
        logger.info(f"Deleted document {doc_id}")
    except Exception as e:
        logger.error(f"Failed to delete document: {e}")
    finally:
        clear_databricks_auth()


async def search_documents_by_query(
    query: str, user_id: str, user_token: str, top_k: int = 5
) -> list[dict]:
    """
    Search documents using Vector Search index.
    Falls back to SQL LIKE search if VS index not available.
    """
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
            logger.warning(f"Vector Search not available, falling back to SQL: {vs_err}")

        # Fallback: SQL keyword search
        keywords = " OR ".join(
            [f"LOWER(text) LIKE '%{w.lower()}%'" for w in query.split()[:5]]
        )
        rows = await asyncio.to_thread(
            core_execute_sql,
            sql_query=f"""SELECT chunk_id, doc_id, filename, page_num, text
                  FROM {CHUNKS_TABLE}
                  WHERE user_id = '{user_id}' AND ({keywords})
                  LIMIT {top_k}""",
        )
        return [dict(r) for r in rows]
    except Exception as e:
        logger.error(f"Document search failed: {e}")
        return []
    finally:
        clear_databricks_auth()
