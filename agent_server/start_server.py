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

            # Cache by EVERY possible identifier
            _cache_token("__latest__", token)  # Always findable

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
    2. Cached by context.user_id (email match)
    3. Cached __latest__ (always set on any browser request)
    4. SP fallback (logs warning)
    """
    # 1. Direct header
    token = request.headers.get("x-forwarded-access-token", "")
    if token:
        logger.info("Using user token from x-forwarded-access-token header")
        return token

    # 2. Cache by user_id
    context = body.get("context", {})
    user_id = context.get("user_id", "")
    if user_id:
        cached = _get_cached_token(user_id)
        if cached:
            logger.info(f"Using cached user token for '{user_id}'")
            return cached

    # 3. Latest cached token
    latest = _get_cached_token("__latest__")
    if latest:
        logger.info("Using __latest__ cached user token")
        return latest

    # 4. SP fallback
    logger.warning(
        f"NO USER TOKEN FOUND. Cache has {len(_token_cache)} entries, "
        f"keys={list(_token_cache.keys())}, context.user_id='{user_id}'. "
        f"Falling back to SP token."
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
