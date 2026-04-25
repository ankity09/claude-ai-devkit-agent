"""
FastAPI server for the Claude + AI Dev Kit agent.

USER AUTH FLOW:
  Browser → Databricks Apps OAuth → x-forwarded-access-token header
  We cache the user's token per user_id, then use it for all Databricks API
  calls so UC permissions are enforced per user (not per SP).
"""

import asyncio
import json
import logging
import os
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

from .agent import run_agent  # noqa: E402

FRONTEND_URL = "http://localhost:3000"

# In-memory token cache: user_id -> (token, timestamp)
# Token from x-forwarded-access-token is cached here when browser requests
# hit our proxy. Then when Frontend's internal POST /invocations arrives
# with context.user_id, we look up the cached token.
_token_cache: dict[str, tuple[str, float]] = {}
_token_cache_lock = asyncio.Lock()
TOKEN_TTL = 3500  # slightly under 1 hour
TOKEN_CACHE_MAX_SIZE = 1000  # prevent unbounded growth


async def _cache_token(user_id: str, token: str):
    async with _token_cache_lock:
        # Evict expired entries if cache is large
        if len(_token_cache) > TOKEN_CACHE_MAX_SIZE:
            now = time.time()
            expired = [k for k, (_, ts) in _token_cache.items() if now - ts >= TOKEN_TTL]
            for k in expired:
                del _token_cache[k]
        _token_cache[user_id] = (token, time.time())
    logger.debug(f"Cached token for user (cache_size={len(_token_cache)})")


async def _get_cached_token(user_id: str) -> str:
    async with _token_cache_lock:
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


class UserTokenMiddleware(BaseHTTPMiddleware):
    """
    Capture x-forwarded-access-token from browser requests.
    Cache by every available identifier so /invocations can find it.
    """

    async def dispatch(self, request: Request, call_next):
        token = request.headers.get("x-forwarded-access-token", "")
        if token:
            # Cache by EVERY possible identifier
            await _cache_token("__latest__", token)  # Always findable

            email = request.headers.get("x-forwarded-email", "")
            if email:
                await _cache_token(email, token)

            user_id = request.headers.get("x-databricks-user-id", "")
            if user_id:
                await _cache_token(user_id, token)
                # Also cache as "id@workspace" format the frontend might use
                ws_id = os.environ.get("DATABRICKS_WORKSPACE_ID", "")
                if ws_id:
                    await _cache_token(f"{user_id}@{ws_id}", token)
        return await call_next(request)


app.add_middleware(UserTokenMiddleware)


async def _resolve_user_token(body: dict, request: Request) -> str:
    """
    Resolve the user's Databricks token.

    1. Direct x-forwarded-access-token header
    2. Cached by context.user_id (email match)
    3. Cached __latest__ (always set on any browser request)
    4. SP fallback (logs warning)
    """
    # 1. Direct header
    token = request.headers.get("x-forwarded-access-token", "")
    if token:
        logger.debug("Using user token from x-forwarded-access-token header")
        return token

    # 2. Cache by user_id
    context = body.get("context", {})
    user_id = context.get("user_id", "")
    if user_id:
        cached = await _get_cached_token(user_id)
        if cached:
            logger.debug("Using cached user token")
            return cached

    # 3. Latest cached token
    latest = await _get_cached_token("__latest__")
    if latest:
        logger.debug("Using __latest__ cached user token")
        return latest

    # 4. SP fallback — do NOT log cache keys (may contain user emails)
    logger.warning(
        f"NO USER TOKEN FOUND (cache_size={len(_token_cache)}). "
        f"Falling back to SP token — UC permissions will NOT be per-user."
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

# Simple per-IP rate limiter (no external dependency)
_rate_limit: dict[str, list[float]] = {}
_rate_limit_lock = asyncio.Lock()
RATE_LIMIT_MAX = 20  # requests per window
RATE_LIMIT_WINDOW = 60  # seconds


async def _check_rate_limit(client_ip: str) -> bool:
    """Return True if request is allowed, False if rate-limited."""
    now = time.time()
    async with _rate_limit_lock:
        if client_ip not in _rate_limit:
            _rate_limit[client_ip] = []
        # Prune old entries
        _rate_limit[client_ip] = [t for t in _rate_limit[client_ip] if now - t < RATE_LIMIT_WINDOW]
        if len(_rate_limit[client_ip]) >= RATE_LIMIT_MAX:
            return False
        _rate_limit[client_ip].append(now)
        return True


@app.post("/invocations")
async def invocations(request: Request):
    client_ip = request.client.host if request.client else "unknown"
    if not await _check_rate_limit(client_ip):
        return JSONResponse(
            _responses_result("Rate limit exceeded. Please wait before sending more requests."),
            status_code=429,
        )

    body = await request.json()
    user_token = await _resolve_user_token(body, request)

    messages = _extract_messages(body)
    if not messages:
        return JSONResponse(_responses_result("No message provided."))

    last_msg = messages[-1]["content"]
    history = messages[:-1]

    result = await run_agent(last_msg, history, user_token)
    text = result.get("content", "No response generated.")

    if body.get("stream"):
        return StreamingResponse(
            _stream_sse(text),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive",
                     "X-Accel-Buffering": "no"},
        )
    return JSONResponse(_responses_result(text))


@app.get("/health")
async def health():
    from .config import LLM_ENDPOINT
    return {
        "status": "ok",
        "llm_endpoint": LLM_ENDPOINT,
        "cached_tokens": len(_token_cache),
    }


# --- Reverse proxy to frontend ---

@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
async def proxy_to_frontend(request: Request, path: str):
    url = f"{FRONTEND_URL}/{path}"
    headers = dict(request.headers)
    headers.pop("host", None)

    async with httpx.AsyncClient(timeout=300) as client:
        try:
            resp = await client.request(
                method=request.method, url=url, headers=headers,
                content=await request.body(), params=request.query_params,
                follow_redirects=False,
            )
            excluded = {"transfer-encoding", "content-encoding", "content-length"}
            return StreamingResponse(
                content=iter([resp.content]),
                status_code=resp.status_code,
                headers={k: v for k, v in resp.headers.items() if k.lower() not in excluded},
                media_type=resp.headers.get("content-type"),
            )
        except httpx.ConnectError:
            return JSONResponse({"error": "Frontend not ready."}, status_code=503)
