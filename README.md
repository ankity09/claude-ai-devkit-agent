# Radius Agent

Enterprise AI assistant for Databricks — a natural language interface to Unity Catalog, SQL warehouses, and data governance, powered by Claude Sonnet 4.6 via Foundation Model API (FMAPI).

Users interact through a custom DuBois-themed React frontend backed by a FastAPI server and a LangGraph ReAct agent with the full AI Dev Kit tool surface. Every API call runs with the authenticated user's own OAuth token, so Unity Catalog permissions are enforced per user, not per service principal.

## Architecture

```
User → Databricks Apps OAuth (per-user UC enforcement)
  → Custom DuBois React frontend
    → FastAPI backend + LangGraph ReAct agent
      → AI Dev Kit tools (in-process, databricks_tools_core)
        → set_databricks_auth(user_token) → Databricks APIs as the user
```

### Key design decisions

- **Colocated AI Dev Kit tools** — `databricks_tools_core` is imported in-process (under `packages/`), not called via remote MCP HTTP. Databricks Apps OAuth proxy blocks app-to-app bearer tokens, so colocating the tools avoids that limitation entirely.
- **Per-user UC enforcement** — The user's `x-forwarded-access-token` from Databricks Apps OAuth is captured on every request and passed through to all Databricks SDK calls via `set_databricks_auth(force_token=True)`. An `asyncio.Lock` serializes auth state to prevent cross-user token bleed.
- **Model switchable** — Change the `LLM_ENDPOINT` env var to switch between Claude Sonnet, Opus, GPT, Llama, or any model served on a Databricks Model Serving endpoint.
- **No `__latest__` token fallback** — If the user token is missing or expired, the request fails rather than falling back to the service principal's token. This is a deliberate fail-closed design.

## Features

### Agent Tools (8 AI Dev Kit + 5 Memory)

| Tool | Description |
|------|-------------|
| `execute_sql` | Execute SQL queries on Databricks (auto-selects serverless warehouse) |
| `execute_sql_multi` | Multi-statement SQL with dependency-aware parallelism |
| `get_table_stats_and_schema` | Table schemas, column types, and row counts for a schema |
| `manage_uc_objects` | Multi-action tool: create/get/list/delete catalogs, schemas, tables, volumes, functions |
| `manage_uc_grants` | Grant/revoke/view UC privileges |
| `manage_uc_tags` | Set/unset tags, comments, and query tags on tables and columns |
| `get_current_user` | Return the authenticated user's identity |
| `search_documents` | Search uploaded PDFs for relevant content (Vector Search + keyword fallback) |
| `search_memory` | Hybrid retrieval from long-term knowledge (pgvector + keyword) |
| `save_memory` | Save important facts from conversations |
| `list_my_memories` | GDPR Art. 15 — view all stored memories |
| `delete_my_memories` | GDPR Art. 17 — delete stored memories |
| `export_my_memories` | GDPR Art. 20 — export memories as JSON |

### Frontend

- Custom DuBois-themed React frontend (not the default e2e-chatbot-app-next template)
- Collapsible sidebar with Chats, Catalog, and Docs tabs
- Catalog explorer with schema/table/column browsing
- Document upload panel (PDF upload + Q&A)
- True streaming via LangGraph `astream_events` (tokens and tool calls in real-time)
- Tool call cards with expandable results

### Backend

- Conversation persistence in Lakebase (AsyncLakebasePool)
- Long-term memory with pgvector (hybrid retrieval: embedding similarity + keyword matching)
- Context compaction (three strategies: `summarize`, `last_n`, `truncate`)
- PII redaction before memory storage (phone, email, SSN, badge numbers, extensions)
- GDPR memory controls (view, delete, export)
- Per-user token caching with TTL (3500s, just under 1 hour)

## Project Structure

```
claude-ai-devkit-agent/
├── app.yaml                        # Databricks Apps launch command + env vars
├── databricks.yml                  # DABs bundle definition (dev + prod targets)
├── pyproject.toml                  # Python project config (uv/pip)
├── .env.example                    # Local dev environment template
├── requirements.txt                # Minimal requirements pointer
│
├── agent_server/                   # FastAPI backend
│   ├── start_server.py             # FastAPI app, routes, OAuth token caching, static file mount
│   ├── agent.py                    # LangGraph ReAct agent, system prompt, streaming
│   ├── tools.py                    # All 8 AI Dev Kit tools with per-user auth closures
│   ├── memory.py                   # Long-term memory: pgvector hybrid retrieval, extraction, dedup
│   ├── memory_tools.py             # LangChain @tool wrappers for memory (incl. GDPR controls)
│   ├── threads.py                  # Conversation thread persistence (Lakebase)
│   ├── documents.py                # PDF upload pipeline: UC Volume → ai_parse_document → chunk → search
│   ├── compaction.py               # Context compaction strategies (summarize/last_n/truncate)
│   ├── db_schema.py                # Async schema management (users, conversations, events, memories)
│   ├── pii.py                      # PII redaction (phone, email, SSN, badge, extension)
│   ├── config.py                   # Environment variable config
│   └── mcp_bridge.py               # MCP server HTTP bridge (fallback path)
│
├── client/                         # React frontend (Vite + Tailwind)
│   ├── src/
│   │   ├── App.tsx                 # Main app layout
│   │   ├── main.tsx                # React entry point
│   │   ├── types.ts                # TypeScript type definitions
│   │   ├── index.css               # Tailwind + DuBois theme styles
│   │   ├── hooks/                  # Custom React hooks
│   │   └── components/
│   │       ├── Sidebar.tsx         # Collapsible sidebar (Chats/Catalog/Docs tabs)
│   │       ├── CatalogExplorer.tsx # UC catalog/schema/table/column browser
│   │       ├── DocumentsPanel.tsx  # PDF upload and document management
│   │       ├── Composer.tsx        # Chat input with file attachment
│   │       ├── MainPanel.tsx       # Chat panel layout
│   │       ├── MessageList.tsx     # Message list container
│   │       ├── MessageRow.tsx      # Individual message rendering
│   │       ├── ToolCard.tsx        # Tool call result card
│   │       ├── AttachButton.tsx    # File attachment button
│   │       ├── Avatar.tsx          # User/assistant avatars
│   │       ├── EmptyState.tsx      # Empty chat state
│   │       └── ScopeChip.tsx       # Permission scope badge
│   ├── build/                      # Vite production output (served by FastAPI)
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   └── tsconfig.json
│
├── packages/                       # Vendored AI Dev Kit packages (in-process)
│   ├── databricks_tools_core/      # Core tool implementations (SQL, UC, dashboards, jobs, etc.)
│   └── databricks_mcp_server/      # MCP server reference (not used at runtime)
│
├── scripts/
│   ├── deploy.sh                   # Full deploy: bundle → source → set user auth scopes
│   ├── grant_lakebase_permissions.py  # Grant Lakebase access to the app's SP
│   └── start_app.py                # Local dev startup script
│
├── design_handoff_dev_kit_agent/   # Design reference assets
├── docs/                           # Additional documentation
└── tests/                          # Test suite
```

## Prerequisites

- **Databricks workspace** with Unity Catalog enabled
- **Claude Sonnet 4.6** (or another model) available via FMAPI on a Model Serving endpoint
- **Lakebase** project provisioned (for conversation persistence and memory)
- **Node.js 18+** (for building the React frontend)
- **Python 3.11+** with `uv` package manager
- **Databricks CLI** configured with a profile for your workspace

## Setup

### 1. Clone and configure

```bash
git clone <repo-url> && cd claude-ai-devkit-agent
cp .env.example .env
# Edit .env with your workspace details
```

### 2. Install Python dependencies

```bash
uv sync
```

### 3. Build the frontend

```bash
cd client
npm install
npm run build
cd ..
```

The production build outputs to `client/build/`, which FastAPI serves as static files at the root path.

### 4. Run locally

```bash
uv run uvicorn agent_server.start_server:app --reload --port 8000
```

The app will be available at `http://localhost:8000`. In local dev mode, ensure your Databricks CLI profile is configured (set `DATABRICKS_CONFIG_PROFILE` in `.env`).

### 5. Deploy to Databricks Apps

```bash
./scripts/deploy.sh --profile <your-cli-profile>
```

The deploy script performs three steps in order:

1. **Bundle deploy** — uploads files and manages the app resource via DABs
2. **Source deploy** — deploys source code without resetting app config
3. **Set user auth scopes** — re-applies the 9 OAuth scopes (bundle deploy wipes them)

### 6. Grant Lakebase permissions

The app's service principal needs access to the Lakebase project:

```bash
uv run python scripts/grant_lakebase_permissions.py <SP_CLIENT_ID> \
    --project claude-agent-db --branch production
```

## Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `DATABRICKS_HOST` | Workspace URL | `https://your-workspace.cloud.databricks.com` |
| `LLM_ENDPOINT` | Model Serving endpoint name | `databricks-claude-sonnet-4-6` |
| `MCP_SERVER_URL` | AI Dev Kit MCP Server URL (fallback path) | `https://mcp-ai-dev-kit-....aws.databricksapps.com` |
| `LAKEBASE_AUTOSCALING_PROJECT` | Lakebase project name | `claude-agent-db` |
| `LAKEBASE_AUTOSCALING_BRANCH` | Lakebase branch | `production` |
| `LAKEBASE_AUTOSCALING_ENDPOINT` | Full Lakebase endpoint path | `projects/.../branches/.../endpoints/primary` |
| `PGHOST` | Lakebase Postgres host | `ep-....database.us-east-1.cloud.databricks.com` |
| `PGDATABASE` | Lakebase database name | `databricks_postgres` |
| `PGSSLMODE` | Postgres SSL mode | `require` |
| `PGUSER` | Lakebase user (service principal client ID) | UUID |
| `MLFLOW_TRACKING_URI` | MLflow tracking URI | `databricks` |
| `MLFLOW_REGISTRY_URI` | MLflow model registry URI | `databricks-uc` |
| `CHAT_APP_PORT` | Frontend dev port (local only) | `3000` |
| `CHAT_PROXY_TIMEOUT_SECONDS` | Request timeout for agent calls | `300` |

## User Auth Scopes

The deploy script configures 9 OAuth scopes for per-user UC enforcement. Each scope grants the app permission to act on behalf of the user for specific Databricks APIs:

| Scope | Grants Access To |
|-------|-----------------|
| `sql` | SQL statement execution on warehouses |
| `catalog.catalogs:read` | List and describe Unity Catalog catalogs |
| `catalog.schemas:read` | List and describe schemas within catalogs |
| `catalog.tables:read` | List and describe tables, views, and columns |
| `catalog.connections` | Manage UC external connections |
| `dashboards.genie` | Genie space interactions |
| `serving.serving-endpoints` | Query and manage Model Serving endpoints |
| `vectorsearch.vector-search-indexes` | Query Vector Search indexes (document search) |
| `files.files` | Read/write files in UC Volumes (PDF upload) |

## Security

- **Per-user UC enforcement** — User's OAuth token from `x-forwarded-access-token` is passed through to all Databricks SDK calls. The agent can only access what the user can access.
- **Auth state serialization** — `asyncio.Lock` prevents concurrent requests from corrupting the global auth state, avoiding cross-user token bleed.
- **Fail-closed auth** — No `__latest__` service principal token fallback. If the user token is missing or expired, the request fails immediately.
- **SQL injection protection** — Regex validation (`^[a-zA-Z0-9_.@-]+$`) and character escaping for all user-supplied identifiers in SQL.
- **Thread ownership verification** — Thread access checks user_id ownership, preventing IDOR (insecure direct object reference) attacks.
- **PII redaction** — Phone numbers, emails, SSNs, badge numbers, and extensions are redacted before storage in long-term memory.
- **Token TTL caching** — User tokens are cached for 3500 seconds (just under 1 hour) and automatically expire.

## Adding / Removing Tools

Tools are defined in `agent_server/tools.py` inside the `create_tools(user_token)` function. Each tool is a `@tool`-decorated async function that captures the user token via closure.

To **add a tool**: Define a new `@tool` function inside `create_tools()`, then add it to the return list at the bottom of the function.

To **remove a tool**: Comment it out or delete it from the return list at the bottom of `create_tools()`:

```python
# agent_server/tools.py — bottom of create_tools()
return [
    # SQL (3)
    execute_sql,
    execute_sql_multi,
    get_table_stats_and_schema,
    # UC Objects & Discovery (1 multi-action)
    manage_uc_objects,
    # UC Governance (2)
    manage_uc_grants,
    manage_uc_tags,
    # Identity (1)
    get_current_user,
    # Documents (1)
    search_documents,
]
```

Memory tools (`search_memory`, `save_memory`, `list_my_memories`, `delete_my_memories`, `export_my_memories`) are added separately in `agent_server/agent.py` inside `_build_agent()`.

## Switching Models

The LLM is configured via the `LLM_ENDPOINT` environment variable. This points to a Databricks Model Serving endpoint name — any model available through FMAPI can be used.

To switch models:

1. **In `app.yaml`** (for deployed apps): Change the `LLM_ENDPOINT` value
2. **In `.env`** (for local dev): Change the `LLM_ENDPOINT` value
3. Redeploy or restart the server

```bash
# Examples
LLM_ENDPOINT=databricks-claude-sonnet-4-6    # Claude Sonnet 4.6 (default)
LLM_ENDPOINT=databricks-claude-opus-4-6      # Claude Opus 4.6
LLM_ENDPOINT=databricks-meta-llama-3-3-70b   # Llama 3.3 70B
LLM_ENDPOINT=databricks-dbrx-instruct        # DBRX
```

The model must be served on a Databricks Model Serving endpoint that supports the ChatCompletion API format (which `ChatDatabricks` from `databricks-langchain` expects).

## Lakebase Schema

The app automatically creates the following tables in Lakebase on first startup:

| Schema | Table | Purpose |
|--------|-------|---------|
| `agent_threads` | `threads` | Conversation thread metadata |
| `agent_threads` | `messages` | Individual messages within threads |
| `claude_agent` | `users` | User identity mapping |
| `claude_agent` | `conversations` | Conversation metadata |
| `claude_agent` | `conversation_events` | Conversation events for compaction |
| `claude_agent` | `knowledge_memories` | Long-term memory with pgvector embeddings |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/invocations` | Main agent invocation (streaming SSE) |
| `GET` | `/api/threads` | List user's conversation threads |
| `POST` | `/api/threads` | Create a new thread |
| `GET` | `/api/threads/{id}/messages` | Get messages in a thread |
| `POST` | `/api/threads/{id}/messages` | Save a message to a thread |
| `PATCH` | `/api/threads/{id}` | Update thread title |
| `GET` | `/api/user` | Get current user info |
| `GET` | `/api/catalog` | List UC catalogs |
| `GET` | `/api/catalog/{catalog}/schemas` | List schemas in a catalog |
| `GET` | `/api/catalog/{catalog}/{schema}/tables` | List tables in a schema |
| `GET` | `/api/catalog/{catalog}/{schema}/{table}/columns` | Describe table columns |
| `POST` | `/api/documents/upload` | Upload and process a PDF |
| `GET` | `/api/documents` | List user's uploaded documents |
| `DELETE` | `/api/documents/{id}` | Delete a document and its chunks |
| `GET` | `/health` | Health check |
