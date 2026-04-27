# PDF Upload + Q&A Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add PDF upload and question-answering to Radius Agent, with persistent document library and ad-hoc analysis, powered by Vector Search and ai_parse_document.

**Architecture:** PDFs are uploaded via the UI (composer drag-drop or Documents tab), stored in a UC Volume, parsed with `ai_parse_document` SQL function, chunked (~500 tokens, 50-token overlap), and indexed in a Vector Search index with managed embeddings (`databricks-gte-large-en`). A new `search_documents` LangGraph tool queries the index filtered by `user_id`, returning relevant chunks as context for Claude to answer questions. Conversation flow: the agent automatically searches documents when the question seems related to uploaded content.

**Tech Stack:** Databricks Vector Search (managed embeddings), Unity Catalog Volumes, `ai_parse_document` SQL function, FastAPI file upload, React drag-and-drop

---

## File Structure

```
agent_server/
  documents.py          (NEW) — Upload, parse, chunk, index pipeline
  start_server.py       (MODIFY) — Add /api/documents/* endpoints
  tools.py              (MODIFY) — Add search_documents tool
  agent.py              (MODIFY) — Include search_documents in tool list

client/src/
  components/
    DocumentsPanel.tsx   (NEW) — Documents tab in sidebar
    AttachButton.tsx      (NEW) — Paperclip button in composer
    Composer.tsx          (MODIFY) — Add attachment button
    Sidebar.tsx           (MODIFY) — Add Documents as third tab
```

---

### Task 1: Backend — Document Processing Pipeline

**Files:**
- Create: `agent_server/documents.py`

This module handles the full pipeline: upload to UC Volume → parse with ai_parse_document → chunk → store in Delta table → index in Vector Search.

- [ ] **Step 1: Create documents.py with infrastructure setup**

```python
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
```

- [ ] **Step 2: Commit**
```bash
git add agent_server/documents.py
git commit -m "feat: add document processing pipeline (upload, parse, chunk, search)"
```

---

### Task 2: Backend — API Endpoints + Agent Tool

**Files:**
- Modify: `agent_server/start_server.py` — Add /api/documents/* endpoints
- Modify: `agent_server/tools.py` — Add search_documents tool
- Modify: `agent_server/agent.py` — Include search_documents in tool list

- [ ] **Step 1: Add document API endpoints to start_server.py**

Add these endpoints after the catalog endpoints:

```python
# --- Document API ---

from . import documents as doc_store

@app.post("/api/documents/upload")
async def upload_document(request: Request):
    """Upload and process a PDF document."""
    form = await request.form()
    file = form.get("file")
    if not file:
        return JSONResponse({"error": "No file provided"}, status_code=400)
    
    content = await file.read()
    filename = file.filename or "document.pdf"
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    user_token = _get_user_token_from_cache(request)
    
    result = await doc_store.upload_and_process(content, filename, user_id, user_token)
    return result

@app.get("/api/documents")
async def list_documents(request: Request):
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    user_token = _get_user_token_from_cache(request)
    docs = await doc_store.list_documents(user_id, user_token)
    return {"documents": docs}

@app.delete("/api/documents/{doc_id}")
async def delete_document(doc_id: str, request: Request):
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    user_token = _get_user_token_from_cache(request)
    await doc_store.delete_document(doc_id, user_id, user_token)
    return {"ok": True}
```

- [ ] **Step 2: Add search_documents tool to tools.py**

Add inside `create_tools()`:

```python
@tool
async def search_documents(query: str, top_k: int = 5) -> str:
    """Search the user's uploaded documents (PDFs) for relevant content.
    Use this when the user asks about their uploaded documents or when you need
    context from files they've shared. Returns relevant text chunks with source info."""
    from . import documents as doc_store
    results = await doc_store.search_documents_by_query(
        query=query, user_id="__from_token__", user_token=user_token, top_k=top_k
    )
    if not results:
        return "No relevant documents found. The user may not have uploaded any PDFs yet."
    
    output = []
    for r in results:
        output.append(f"**{r.get('filename', 'unknown')}** (page {r.get('page_num', '?')}):\n{r.get('text', '')[:500]}")
    return "\n\n---\n\n".join(output)
```

Add `search_documents` to the return list in `create_tools()`.

- [ ] **Step 3: Add search_documents to agent.py**

In the system prompt, add under Memory section:
```
**Documents:**
- Search uploaded PDFs for relevant content (search_documents)
```

- [ ] **Step 4: Commit**
```bash
git add agent_server/start_server.py agent_server/tools.py agent_server/agent.py
git commit -m "feat: add document API endpoints and search_documents agent tool"
```

---

### Task 3: Frontend — Documents Tab in Sidebar

**Files:**
- Create: `client/src/components/DocumentsPanel.tsx`
- Modify: `client/src/components/Sidebar.tsx` — Add third tab

- [ ] **Step 1: Create DocumentsPanel.tsx**

A panel that:
- Fetches documents from `GET /api/documents`
- Shows each document with filename, chunk count, upload date
- Has a delete button per document
- Has an "Upload PDF" button at the top that opens a file picker
- Upload via `POST /api/documents/upload` (FormData with file)
- Shows upload progress/status
- DuBois styling: mono filenames, muted metadata, destructive color for delete

- [ ] **Step 2: Add Documents as third tab in Sidebar.tsx**

Add a third tab icon (document/file icon) alongside Chats and Catalog. When active, render `DocumentsPanel` instead of thread list or catalog explorer.

- [ ] **Step 3: Build and verify**
```bash
cd client && npm run build
```

- [ ] **Step 4: Commit**
```bash
git add client/src/components/DocumentsPanel.tsx client/src/components/Sidebar.tsx
git commit -m "feat: add Documents tab in sidebar for PDF management"
```

---

### Task 4: Frontend — Composer Attachment Button

**Files:**
- Create: `client/src/components/AttachButton.tsx`
- Modify: `client/src/components/Composer.tsx` — Add paperclip button

- [ ] **Step 1: Create AttachButton.tsx**

A button component that:
- Shows a paperclip icon in the composer row (before "Add context")
- Click opens a file picker (accept=".pdf")
- On file select, uploads via `POST /api/documents/upload`
- Shows a small badge with filename when a PDF was just uploaded
- After upload completes, auto-inserts a system note into the chat: "📄 Uploaded: {filename}"

- [ ] **Step 2: Add AttachButton to Composer.tsx**

Add the paperclip button to the composer row, before the "Add context" chip.

- [ ] **Step 3: Build and verify**
```bash
cd client && npm run build
```

- [ ] **Step 4: Commit**
```bash
git add client/src/components/AttachButton.tsx client/src/components/Composer.tsx
git commit -m "feat: add PDF attachment button in composer"
```

---

### Task 5: Infrastructure Setup via AI Dev Kit

**No code changes** — run these via the AI Dev Kit MCP tools to set up the Databricks resources.

- [ ] **Step 1: Create UC schema and volume**
```
manage_uc_objects(object_type="schema", action="create", catalog_name="ankit_yadav", name="agent_docs")
manage_uc_objects(object_type="volume", action="create", catalog_name="ankit_yadav", schema_name="agent_docs", name="documents")
```

- [ ] **Step 2: Create Vector Search endpoint (if not exists)**
```
manage_vs_endpoint(action="create", name="agent-docs-vs-endpoint")
```

- [ ] **Step 3: Create Vector Search index on chunks table**

After the Delta table has been created (by the first document upload), create a managed embedding index:
```
manage_vs_index(
    action="create",
    index_name="ankit_yadav.agent_docs.document_chunks_index",
    endpoint_name="agent-docs-vs-endpoint",
    source_table="ankit_yadav.agent_docs.document_chunks",
    primary_key="chunk_id",
    embedding_source_column="text",
    embedding_model_endpoint="databricks-gte-large-en",
    sync_mode="TRIGGERED"
)
```

- [ ] **Step 4: Grant SP permissions on the new schema**
```
manage_uc_grants(action="grant", securable_type="schema", full_name="ankit_yadav.agent_docs", principal="616a75aa-381b-4d45-b927-cf19f554ec41", privileges=["ALL_PRIVILEGES"])
```

---

### Deploy

- [ ] **Step 1: Build frontend**
```bash
cd client && npm run build
```

- [ ] **Step 2: Deploy**
```bash
bash scripts/deploy.sh --profile stable-trvrmk
```

- [ ] **Step 3: Upload client build**
```bash
databricks workspace import-dir client/build /Workspace/Users/ankit.yadav@databricks.com/.bundle/claude_ai_devkit_agent/dev/files/client/build --overwrite --profile stable-trvrmk
```

- [ ] **Step 4: Test**
1. Open the app, go to Documents tab, upload a PDF
2. Ask "What does the PDF say about X?"
3. Verify the agent uses search_documents tool
4. Hard refresh — verify document persists in the library
