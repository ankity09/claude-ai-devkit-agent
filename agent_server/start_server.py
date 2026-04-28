"""
FastAPI server for the Claude + AI Dev Kit agent.

USER AUTH FLOW:
  Browser → Databricks Apps OAuth → x-forwarded-access-token header
  We cache the user's token per user_id, then use it for all Databricks API
  calls so UC permissions are enforced per user (not per SP).
"""

import json
import logging
import os
import sys
import time
import uuid

from dotenv import load_dotenv

load_dotenv(".env", override=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

experiment_id = os.environ.get("MLFLOW_EXPERIMENT_ID")
if experiment_id:
    try:
        import mlflow
        mlflow.set_experiment(experiment_id=experiment_id)
    except Exception:
        pass

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: E402
from starlette.middleware.base import BaseHTTPMiddleware  # noqa: E402
import httpx  # noqa: E402

from .agent import run_agent, stream_agent  # noqa: E402
from . import threads as thread_store  # noqa: E402
from . import documents as doc_store  # noqa: E402

# Frontend is served as static files from client/build/ (no separate process)

# In-memory token cache: user_id -> (token, timestamp)
# Token from x-forwarded-access-token is cached here when browser requests
# hit our proxy. Then when Frontend's internal POST /invocations arrives
# with context.user_id, we look up the cached token.
_token_cache: dict[str, tuple[str, float]] = {}
TOKEN_TTL = 3500  # slightly under 1 hour


def _cache_token(user_id: str, token: str):
    _token_cache[user_id] = (token, time.time())
    logger.info(f"Cached user token for {user_id} (len={len(token)})")


def _get_cached_token(user_id: str) -> str:
    if user_id in _token_cache:
        token, ts = _token_cache[user_id]
        if time.time() - ts < TOKEN_TTL:
            return token
        del _token_cache[user_id]
    return ""


app = FastAPI(title="Claude + AI Dev Kit Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _decode_jwt_scopes(token: str) -> str:
    """Decode JWT payload to extract scopes (no verification, just inspection)."""
    try:
        import base64
        parts = token.split(".")
        if len(parts) < 2:
            return "not-a-jwt"
        payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
        decoded = base64.b64decode(payload)
        import json
        claims = json.loads(decoded)
        scope = claims.get("scope", claims.get("scp", "NOT_FOUND"))
        sub = claims.get("sub", "unknown")
        exp = claims.get("exp", "unknown")
        return f"sub={sub}, scope={scope}, exp={exp}"
    except Exception as e:
        return f"decode-error: {e}"


class UserTokenMiddleware(BaseHTTPMiddleware):
    """
    Capture x-forwarded-access-token from browser requests.
    Cache by every available identifier so /invocations can find it.
    """

    async def dispatch(self, request: Request, call_next):
        token = request.headers.get("x-forwarded-access-token", "")
        if token:
            # DECODE THE JWT to see what scopes it actually has
            jwt_info = _decode_jwt_scopes(token)
            logger.info(f"USER TOKEN JWT: {jwt_info}")

            # Cache by user identifiers only — no __latest__ to prevent token leakage
            email = request.headers.get("x-forwarded-email", "")
            if email:
                _cache_token(email, token)

            user_id = request.headers.get("x-databricks-user-id", "")
            if user_id:
                _cache_token(user_id, token)
                # Also cache as "id@workspace" format the frontend might use
                ws_id = os.environ.get("DATABRICKS_WORKSPACE_ID", "")
                if ws_id:
                    _cache_token(f"{user_id}@{ws_id}", token)
        return await call_next(request)


app.add_middleware(UserTokenMiddleware)


def _resolve_user_token(body: dict, request: Request) -> str:
    """
    Resolve the user's Databricks token.

    1. Direct x-forwarded-access-token header
    2. Cached by context.user_id (email match only — no __latest__)
    3. SP fallback (last resort for dev/testing)
    """
    # 1. Direct header
    token = request.headers.get("x-forwarded-access-token", "")
    if token:
        logger.info("Using user token from x-forwarded-access-token header")
        return token

    # 2. Cache by user_id (email match only — no __latest__)
    context = body.get("context", {})
    user_id = context.get("user_id", "")
    if user_id:
        cached = _get_cached_token(user_id)
        if cached:
            logger.info(f"Using cached user token for '{user_id}'")
            return cached

    # 3. SP fallback (last resort for dev/testing)
    logger.warning(
        f"NO USER TOKEN FOUND. Cache has {len(_token_cache)} entries, "
        f"context.user_id='{user_id}'. "
        f"Falling back to SP token — per-user UC NOT enforced."
    )
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        return w.config.token
    except Exception:
        pass

    return os.environ.get("DATABRICKS_TOKEN", "")


# --- Responses API helpers ---

def _extract_messages(body: dict) -> list[dict]:
    messages = []
    for item in body.get("input", []):
        role = item.get("role", "user")
        content = item.get("content", "")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            parts = []
            for p in content:
                if isinstance(p, dict):
                    parts.append(p.get("text", ""))
                elif isinstance(p, str):
                    parts.append(p)
            text = " ".join(parts)
        else:
            text = str(content)
        if text:
            messages.append({"role": role, "content": text})
    return messages


def _responses_result(text: str) -> dict:
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"
    return {
        "id": f"resp_{uuid.uuid4().hex[:24]}",
        "output": [{
            "type": "message", "id": msg_id, "role": "assistant",
            "content": [{"type": "output_text", "text": text}],
            "status": "completed",
        }],
        "status": "completed",
    }


async def _stream_sse(text: str):
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"
    resp_id = f"resp_{uuid.uuid4().hex[:24]}"
    chunk_size = 50
    for i in range(0, len(text), chunk_size):
        yield f"data: {json.dumps({'type': 'response.output_text.delta', 'item_id': msg_id, 'output_index': 0, 'content_index': 0, 'delta': text[i:i+chunk_size]})}\n\n"
    item = {"type": "message", "id": msg_id, "role": "assistant",
            "content": [{"type": "output_text", "text": text}], "status": "completed"}
    yield f"data: {json.dumps({'type': 'response.output_item.done', 'item': item, 'output_index': 0})}\n\n"
    yield f"data: {json.dumps({'type': 'response.completed', 'response': {'id': resp_id, 'output': [item], 'status': 'completed'}})}\n\n"


# --- Endpoints ---

@app.post("/invocations")
async def invocations(request: Request):
    body = await request.json()
    user_token = _resolve_user_token(body, request)

    messages = _extract_messages(body)
    if not messages:
        return JSONResponse(_responses_result("No message provided."))

    last_msg = messages[-1]["content"]
    history = messages[:-1]

    if body.get("stream"):
        # TRUE STREAMING: yield SSE events as Claude generates tokens
        return StreamingResponse(
            stream_agent(last_msg, history, user_token),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive",
                     "X-Accel-Buffering": "no"},
        )

    # Non-streaming fallback
    result = await run_agent(last_msg, history, user_token)
    text = result.get("content", "No response generated.")
    return JSONResponse(_responses_result(text))


# --- Thread API ---

@app.get("/api/threads")
async def list_threads(request: Request):
    """List all threads for the current user."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    threads = await thread_store.list_threads(user_id)
    return {"threads": threads}


@app.post("/api/threads")
async def create_thread(request: Request):
    """Create a new thread."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    body = await request.json()
    title = body.get("title", "New chat")
    thread = await thread_store.create_thread(user_id, title)
    return thread


@app.get("/api/threads/{thread_id}/messages")
async def get_thread_messages(thread_id: str, request: Request):
    """Get all messages in a thread."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    messages = await thread_store.get_messages(thread_id, user_id)
    return {"messages": messages}


@app.post("/api/threads/{thread_id}/messages")
async def save_thread_message(thread_id: str, request: Request):
    """Save a message to a thread."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    body = await request.json()
    await thread_store.save_message(thread_id, body["role"], body["content"], user_id)
    return {"ok": True}


@app.patch("/api/threads/{thread_id}")
async def update_thread(thread_id: str, request: Request):
    """Update thread title."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    body = await request.json()
    if "title" in body:
        await thread_store.update_thread_title(thread_id, body["title"], user_id)
    return {"ok": True}


@app.get("/api/user")
async def get_user(request: Request):
    email = request.headers.get("x-forwarded-email", "anonymous")
    username = email.split("@")[0] if "@" in email else email
    return {
        "email": email,
        "username": username,
        "catalog": "ankit_yadav",  # TODO: make configurable
        "warehouse": os.environ.get("LLM_ENDPOINT", "claude-sonnet-4-6"),
    }


def _get_user_token_from_cache(request: Request) -> str:
    """Resolve user token for GET requests (no body)."""
    token = request.headers.get("x-forwarded-access-token", "")
    if token:
        return token
    # Try to find by email
    email = request.headers.get("x-forwarded-email", "")
    if email:
        cached = _get_cached_token(email)
        if cached:
            return cached
    # SP fallback
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        logger.warning("Using SP token — per-user UC NOT enforced")
        return w.config.token
    except Exception:
        pass
    return os.environ.get("DATABRICKS_TOKEN", "")


# --- Catalog API (with caching) ---

import asyncio as _asyncio  # noqa: E402
import re as _re  # noqa: E402

_NAME_RE = _re.compile(r'^[a-zA-Z0-9_]{1,255}$')


def _validate_name(name: str) -> bool:
    return bool(_NAME_RE.match(name))

_catalog_cache: dict[str, tuple[dict, float]] = {}
CATALOG_CACHE_TTL = 300  # 5 minutes


async def _cached_catalog_query(cache_key: str, sql: str, user_token: str) -> dict:
    """Run a catalog query with 5-min cache."""
    if cache_key in _catalog_cache:
        result, ts = _catalog_cache[cache_key]
        if time.time() - ts < CATALOG_CACHE_TTL:
            return result

    _packages_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "packages")
    if _packages_dir not in sys.path:
        sys.path.insert(0, _packages_dir)
    from databricks_tools_core.auth import set_databricks_auth, clear_databricks_auth
    from databricks_tools_core.sql import execute_sql as _core_execute_sql

    host = os.environ.get("DATABRICKS_HOST", "")
    set_databricks_auth(host=host, token=user_token, force_token=True)
    try:
        rows = await _asyncio.to_thread(_core_execute_sql, sql_query=sql)
        result = {"rows": rows}
        _catalog_cache[cache_key] = (result, time.time())
        return result
    except Exception as e:
        return {"rows": [], "error": str(e)}
    finally:
        clear_databricks_auth()


@app.get("/api/catalog")
async def list_catalogs_api(request: Request):
    user_token = _get_user_token_from_cache(request)
    data = await _cached_catalog_query("catalogs", "SHOW CATALOGS", user_token)
    if "error" in data:
        return {"catalogs": [], "error": data["error"]}
    return {"catalogs": [r.get("catalog", r.get("catalog_name", "")) for r in data["rows"]]}


@app.get("/api/catalog/{catalog_name}/schemas")
async def list_schemas_api(catalog_name: str, request: Request):
    if not _validate_name(catalog_name):
        return JSONResponse({"error": "Invalid catalog name"}, status_code=400)
    user_token = _get_user_token_from_cache(request)
    data = await _cached_catalog_query(
        f"schemas:{catalog_name}", f"SHOW SCHEMAS IN `{catalog_name}`", user_token
    )
    if "error" in data:
        return {"schemas": [], "error": data["error"]}
    return {"schemas": [r.get("databaseName", r.get("schema_name", r.get("namespace", ""))) for r in data["rows"]]}


@app.get("/api/catalog/{catalog_name}/{schema_name}/tables")
async def list_tables_api(catalog_name: str, schema_name: str, request: Request):
    if not _validate_name(catalog_name):
        return JSONResponse({"error": "Invalid catalog name"}, status_code=400)
    if not _validate_name(schema_name):
        return JSONResponse({"error": "Invalid schema name"}, status_code=400)
    user_token = _get_user_token_from_cache(request)
    data = await _cached_catalog_query(
        f"tables:{catalog_name}.{schema_name}",
        f"SHOW TABLES IN `{catalog_name}`.`{schema_name}`",
        user_token,
    )
    if "error" in data:
        return {"tables": [], "error": data["error"]}
    return {"tables": [r.get("tableName", r.get("table_name", "")) for r in data["rows"]]}


@app.get("/api/catalog/{catalog_name}/{schema_name}/{table_name}/columns")
async def get_table_columns_api(catalog_name: str, schema_name: str, table_name: str, request: Request):
    """Describe a table's columns."""
    if not _validate_name(catalog_name):
        return JSONResponse({"error": "Invalid catalog name"}, status_code=400)
    if not _validate_name(schema_name):
        return JSONResponse({"error": "Invalid schema name"}, status_code=400)
    if not _validate_name(table_name):
        return JSONResponse({"error": "Invalid table name"}, status_code=400)
    import asyncio as _asyncio
    user_token = _get_user_token_from_cache(request)

    _packages_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "packages")
    if _packages_dir not in sys.path:
        sys.path.insert(0, _packages_dir)
    from databricks_tools_core.auth import set_databricks_auth, clear_databricks_auth
    from databricks_tools_core.sql import execute_sql as _core_execute_sql

    host = os.environ.get("DATABRICKS_HOST", "")
    set_databricks_auth(host=host, token=user_token, force_token=True)
    try:
        rows = await _asyncio.to_thread(
            _core_execute_sql,
            sql_query=f"DESCRIBE TABLE `{catalog_name}`.`{schema_name}`.`{table_name}`",
        )
        columns = []
        for r in rows:
            col_name = r.get("col_name", r.get("column_name", ""))
            data_type = r.get("data_type", r.get("type", ""))
            # DESCRIBE TABLE returns partition/metadata rows with empty col_name or starting with #
            if col_name and not col_name.startswith("#"):
                columns.append({"name": col_name, "type": data_type})
        return {"columns": columns}
    except Exception as e:
        return {"columns": [], "error": str(e)}
    finally:
        clear_databricks_auth()


# --- Document API ---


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
    """List all documents for the current user."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    user_token = _get_user_token_from_cache(request)
    docs = await doc_store.list_documents(user_id, user_token)
    return {"documents": docs}


@app.delete("/api/documents/{doc_id}")
async def delete_document(doc_id: str, request: Request):
    """Delete a document and its chunks."""
    user_id = request.headers.get("x-forwarded-email", "anonymous")
    user_token = _get_user_token_from_cache(request)
    await doc_store.delete_document(doc_id, user_id, user_token)
    return {"ok": True}


@app.get("/health")
async def health():
    from .config import LLM_ENDPOINT
    return {
        "status": "ok",
        "llm_endpoint": LLM_ENDPOINT,
        "cached_tokens": len(_token_cache),
    }


# --- Static file serving for the custom DuBois frontend ---

import pathlib  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

# Find the client build directory
_build_candidates = [
    pathlib.Path(__file__).parent.parent / "client" / "build",
    pathlib.Path("/app/python/source_code/client/build"),
]
_static_dir = None
for p in _build_candidates:
    if p.is_dir() and (p / "index.html").exists():
        _static_dir = p
        break

if _static_dir:
    logger.info(f"Serving frontend from {_static_dir}")
    # Serve assets with cache
    app.mount("/assets", StaticFiles(directory=str(_static_dir / "assets")), name="assets")

    # SPA fallback — serve index.html for all non-API routes
    @app.get("/{path:path}")
    async def serve_spa(request: Request, path: str):
        file_path = _static_dir / path
        if file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(_static_dir / "index.html"))
else:
    logger.warning("No client build found — frontend will not be served")

    @app.get("/")
    async def no_frontend():
        return {"message": "Claude + AI Dev Kit Agent", "note": "No frontend build found. Run 'cd client && npm run build'."}
