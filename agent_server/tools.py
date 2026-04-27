"""
Full AI Dev Kit tool surface -- all tools backed by databricks_tools_core
with per-user token auth via set_databricks_auth.

Tools are created per-request via create_tools(user_token) which captures
the token in a closure. Each tool calls set_databricks_auth before execution
and clear_databricks_auth after.
"""

import asyncio
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional, Union

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Add packages directory to Python path
# ---------------------------------------------------------------------------
_packages_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "packages")
if _packages_dir not in sys.path:
    sys.path.insert(0, _packages_dir)

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------
from databricks_tools_core.auth import (  # noqa: E402
    set_databricks_auth,
    clear_databricks_auth,
    get_workspace_client,
)

# ---------------------------------------------------------------------------
# Core function imports -- SQL
# ---------------------------------------------------------------------------
from databricks_tools_core.sql import (  # noqa: E402
    execute_sql as core_execute_sql,
    execute_sql_multi as core_execute_sql_multi,
    get_table_stats_and_schema as core_get_table_stats,
    list_warehouses as core_list_warehouses,
    get_best_warehouse as core_get_best_warehouse,
    get_volume_folder_details as core_get_volume_folder_details,
    TableStatLevel,
)

# ---------------------------------------------------------------------------
# Core function imports -- Unity Catalog
# ---------------------------------------------------------------------------
from databricks_tools_core.unity_catalog import (  # noqa: E402
    # Catalogs
    list_catalogs as core_list_catalogs,
    get_catalog as core_get_catalog,
    create_catalog as core_create_catalog,
    update_catalog as core_update_catalog,
    delete_catalog as core_delete_catalog,
    # Schemas
    list_schemas as core_list_schemas,
    get_schema as core_get_schema,
    create_schema as core_create_schema,
    update_schema as core_update_schema,
    delete_schema as core_delete_schema,
    # Tables
    list_tables as core_list_tables,
    get_table as core_get_table,
    delete_table as core_delete_table,
    # Volumes
    list_volumes as core_list_volumes,
    get_volume as core_get_volume,
    create_volume as core_create_volume,
    delete_volume as core_delete_volume,
    # Volume files
    list_volume_files as core_list_volume_files,
    upload_to_volume as core_upload_to_volume,
    download_from_volume as core_download_from_volume,
    delete_from_volume as core_delete_from_volume,
    create_volume_directory as core_create_volume_directory,
    # Functions
    list_functions as core_list_functions,
    get_function as core_get_function,
    delete_function as core_delete_function,
    # Grants
    grant_privileges as core_grant_privileges,
    revoke_privileges as core_revoke_privileges,
    get_grants as core_get_grants,
    get_effective_grants as core_get_effective_grants,
    # Tags
    set_tags as core_set_tags,
    unset_tags as core_unset_tags,
    set_comment as core_set_comment,
    query_table_tags as core_query_table_tags,
    query_column_tags as core_query_column_tags,
)

# ---------------------------------------------------------------------------
# Core function imports -- Dashboards
# ---------------------------------------------------------------------------
from databricks_tools_core.aibi_dashboards import (  # noqa: E402
    create_or_update_dashboard as core_create_or_update_dashboard,
    get_dashboard as core_get_dashboard,
    list_dashboards as core_list_dashboards,
    publish_dashboard as core_publish_dashboard,
    trash_dashboard as core_trash_dashboard,
    unpublish_dashboard as core_unpublish_dashboard,
)

# ---------------------------------------------------------------------------
# Core function imports -- Compute / Code Execution
# ---------------------------------------------------------------------------
from databricks_tools_core.compute import (  # noqa: E402
    run_code_on_serverless as core_run_code_on_serverless,
    list_clusters as core_list_clusters,
)

# ---------------------------------------------------------------------------
# Core function imports -- Model Serving
# ---------------------------------------------------------------------------
from databricks_tools_core.serving import (  # noqa: E402
    list_serving_endpoints as core_list_serving_endpoints,
    get_serving_endpoint_status as core_get_serving_endpoint_status,
    query_serving_endpoint as core_query_serving_endpoint,
)

# ---------------------------------------------------------------------------
# Core function imports -- Jobs
# ---------------------------------------------------------------------------
from databricks_tools_core.jobs import (  # noqa: E402
    list_jobs as core_list_jobs,
    get_job as core_get_job,
    find_job_by_name as core_find_job_by_name,
    create_job as core_create_job,
    update_job as core_update_job,
    delete_job as core_delete_job,
    run_job_now as core_run_job_now,
    get_run as core_get_run,
    cancel_run as core_cancel_run,
    list_runs as core_list_runs,
    wait_for_run as core_wait_for_run,
)

# ---------------------------------------------------------------------------
# Core function imports -- Pipelines (SDP)
# ---------------------------------------------------------------------------
from databricks_tools_core.spark_declarative_pipelines.pipelines import (  # noqa: E402
    create_or_update_pipeline as core_create_or_update_pipeline,
    get_pipeline as core_get_pipeline,
    delete_pipeline as core_delete_pipeline,
    start_update as core_start_update,
    stop_pipeline as core_stop_pipeline,
    get_pipeline_events as core_get_pipeline_events,
    find_pipeline_by_name as core_find_pipeline_by_name,
)

# ---------------------------------------------------------------------------
# Core function imports -- Genie (via AgentBricksManager)
# ---------------------------------------------------------------------------
from databricks_tools_core.agent_bricks import AgentBricksManager  # noqa: E402

# ---------------------------------------------------------------------------
# Workspace host resolution
# ---------------------------------------------------------------------------
WORKSPACE_HOST = os.environ.get("DATABRICKS_HOST", "")
if not WORKSPACE_HOST:
    try:
        from databricks.sdk.core import Config
        WORKSPACE_HOST = Config().host
    except Exception:
        pass

logger.info(f"WORKSPACE_HOST resolved to: '{WORKSPACE_HOST}'")
if not WORKSPACE_HOST:
    logger.error("WORKSPACE_HOST is EMPTY -- set_databricks_auth will fall back to SP OAuth!")


# ============================================================================
# Helpers
# ============================================================================


def _format_markdown(rows: List[Dict[str, Any]]) -> str:
    """Format SQL result rows as a compact markdown table."""
    if not rows:
        return "(no results)"
    columns = list(rows[0].keys())
    lines = ["| " + " | ".join(columns) + " |"]
    lines.append("| " + " | ".join("---" for _ in columns) + " |")
    for row in rows:
        cells = [str(row.get(c, "")).replace("|", "\\|") for c in columns]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append(f"\n({len(rows)} row{'s' if len(rows) != 1 else ''})")
    return "\n".join(lines)


def _to_dict(obj: Any) -> Dict[str, Any]:
    """Convert SDK objects to serializable dicts."""
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "as_dict"):
        return obj.as_dict()
    if hasattr(obj, "model_dump"):
        return obj.model_dump(exclude_none=True)
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return vars(obj)


def _to_dict_list(items: list) -> List[Dict[str, Any]]:
    """Convert a list of SDK objects to serializable dicts."""
    return [_to_dict(item) for item in items]


async def _with_auth(func, user_token: str, **kwargs) -> str:
    """Run a sync AI Dev Kit function with the user's auth context.

    Sets per-user auth before, clears after. Serializes result to string.
    """
    set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
    try:
        result = await asyncio.to_thread(func, **kwargs)
        if isinstance(result, str):
            return result
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return _format_markdown(result)
        return json.dumps(result, indent=2, default=str)
    except Exception as e:
        logger.error(f"Tool error in {func.__name__ if hasattr(func, '__name__') else func}: {e}")
        return f"Error: {e}"
    finally:
        clear_databricks_auth()


async def _with_auth_raw(func, user_token: str, **kwargs) -> Any:
    """Run a sync AI Dev Kit function with the user's auth context.

    Returns the raw Python object (dict/list) instead of serializing to string.
    """
    set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
    try:
        return await asyncio.to_thread(func, **kwargs)
    except Exception as e:
        logger.error(f"Tool error in {func.__name__ if hasattr(func, '__name__') else func}: {e}")
        return {"error": str(e)}
    finally:
        clear_databricks_auth()


# ============================================================================
# Tool factory
# ============================================================================


def create_tools(user_token: str) -> list:
    """Create ALL AI Dev Kit tools bound to a user's token for UC enforcement.

    Tools are grouped by category. Each tool captures user_token via closure
    and uses _with_auth to set/clear per-request auth.
    """

    # ========================================================================
    # 1. SQL TOOLS
    # ========================================================================

    @tool
    async def execute_sql(sql_query: str) -> str:
        """Execute a SQL query on Databricks. Use for SELECT, SHOW, DESCRIBE, CREATE, INSERT, etc.
        Auto-selects a serverless warehouse. Results returned as markdown table.
        Always use fully qualified names: catalog.schema.table"""
        return await _with_auth(core_execute_sql, user_token, sql_query=sql_query)

    @tool
    async def execute_sql_multi(sql_content: str) -> str:
        """Execute multiple SQL statements with dependency-aware parallelism.
        Independent queries run in parallel. Pass all statements as a single string
        separated by semicolons. Returns results for each statement."""
        result = await _with_auth_raw(
            core_execute_sql_multi, user_token, sql_content=sql_content
        )
        return json.dumps(result, indent=2, default=str)

    @tool
    async def get_table_stats_and_schema(catalog: str, schema_name: str) -> str:
        """Get table names, column schemas, and row counts for all tables in a schema.
        Use this BEFORE writing SQL to understand available data and column types.
        table_stat_level is SIMPLE by default (includes row counts)."""
        result = await _with_auth_raw(
            core_get_table_stats, user_token,
            catalog=catalog, schema=schema_name,
            table_stat_level=TableStatLevel.SIMPLE,
        )
        if hasattr(result, "model_dump"):
            result = result.model_dump(exclude_none=True)
        return json.dumps(result, indent=2, default=str)

    # ========================================================================
    # 2. UNITY CATALOG DISCOVERY TOOLS
    # ========================================================================

    @tool
    async def manage_uc_objects(
        object_type: str,
        action: str,
        name: Optional[str] = None,
        full_name: Optional[str] = None,
        catalog_name: Optional[str] = None,
        schema_name: Optional[str] = None,
        comment: Optional[str] = None,
        volume_type: Optional[str] = None,
        force: bool = False,
    ) -> str:
        """Manage Unity Catalog namespace objects: catalog, schema, volume, function, table.

        object_type: "catalog", "schema", "volume", "function", "table".
        action: "create", "get", "list", "delete" (varies by object_type).

        Parameters by object_type:
        - catalog: create(name, comment?), get/delete(full_name or name), list().
        - schema: create(catalog_name, name, comment?), get/delete(full_name), list(catalog_name).
        - table: get(full_name), list(catalog_name, schema_name), delete(full_name).
        - volume: create(catalog_name, schema_name, name, volume_type?), get/delete(full_name), list(catalog_name, schema_name).
        - function: get/delete(full_name), list(catalog_name, schema_name).

        full_name format: "catalog" or "catalog.schema" or "catalog.schema.object"."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            otype = object_type.lower()
            result: Any = None

            if otype == "catalog":
                if action == "create":
                    result = _to_dict(await asyncio.to_thread(core_create_catalog, name=name, comment=comment))
                elif action == "get":
                    result = _to_dict(await asyncio.to_thread(core_get_catalog, catalog_name=full_name or name))
                elif action == "list":
                    result = {"items": _to_dict_list(await asyncio.to_thread(core_list_catalogs))}
                elif action == "delete":
                    await asyncio.to_thread(core_delete_catalog, catalog_name=full_name or name, force=force)
                    result = {"status": "deleted", "catalog": full_name or name}

            elif otype == "schema":
                if action == "create":
                    result = _to_dict(await asyncio.to_thread(core_create_schema, catalog_name=catalog_name, schema_name=name, comment=comment))
                elif action == "get":
                    result = _to_dict(await asyncio.to_thread(core_get_schema, full_schema_name=full_name))
                elif action == "list":
                    result = {"items": _to_dict_list(await asyncio.to_thread(core_list_schemas, catalog_name=catalog_name))}
                elif action == "delete":
                    await asyncio.to_thread(core_delete_schema, full_schema_name=full_name)
                    result = {"status": "deleted", "schema": full_name}

            elif otype == "table":
                if action == "get":
                    result = _to_dict(await asyncio.to_thread(core_get_table, full_table_name=full_name))
                elif action == "list":
                    result = {"items": _to_dict_list(await asyncio.to_thread(core_list_tables, catalog_name=catalog_name, schema_name=schema_name))}
                elif action == "delete":
                    await asyncio.to_thread(core_delete_table, full_table_name=full_name)
                    result = {"status": "deleted", "table": full_name}

            elif otype == "volume":
                if action == "create":
                    result = _to_dict(await asyncio.to_thread(
                        core_create_volume, catalog_name=catalog_name, schema_name=schema_name,
                        name=name, volume_type=volume_type or "MANAGED", comment=comment,
                    ))
                elif action == "get":
                    result = _to_dict(await asyncio.to_thread(core_get_volume, full_volume_name=full_name))
                elif action == "list":
                    result = {"items": _to_dict_list(await asyncio.to_thread(core_list_volumes, catalog_name=catalog_name, schema_name=schema_name))}
                elif action == "delete":
                    await asyncio.to_thread(core_delete_volume, full_volume_name=full_name)
                    result = {"status": "deleted", "volume": full_name}

            elif otype == "function":
                if action == "get":
                    result = _to_dict(await asyncio.to_thread(core_get_function, full_function_name=full_name))
                elif action == "list":
                    result = {"items": _to_dict_list(await asyncio.to_thread(core_list_functions, catalog_name=catalog_name, schema_name=schema_name))}
                elif action == "delete":
                    await asyncio.to_thread(core_delete_function, full_function_name=full_name, force=force)
                    result = {"status": "deleted", "function": full_name}

            if result is None:
                result = {"error": f"Invalid object_type='{object_type}' or action='{action}'"}

            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_uc_objects error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 3. UC GRANTS TOOL
    # ========================================================================

    @tool
    async def manage_uc_grants(
        action: str,
        securable_type: str,
        full_name: str,
        principal: Optional[str] = None,
        privileges: Optional[List[str]] = None,
    ) -> str:
        """Manage Unity Catalog permissions: grant, revoke, get, get_effective.

        securable_type: catalog/schema/table/volume/function/storage_credential/external_location.
        full_name: Full UC name (e.g., "catalog.schema.table").
        principal: User, group, or service principal (e.g., "user@example.com").
        privileges: List of privileges. Common values:
          - catalog: USE_CATALOG, CREATE_SCHEMA, ALL_PRIVILEGES
          - schema: USE_SCHEMA, CREATE_TABLE, CREATE_FUNCTION, ALL_PRIVILEGES
          - table: SELECT, MODIFY, ALL_PRIVILEGES
          - volume: READ_VOLUME, WRITE_VOLUME, ALL_PRIVILEGES"""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "grant":
                result = await asyncio.to_thread(
                    core_grant_privileges, securable_type=securable_type,
                    full_name=full_name, principal=principal, privileges=privileges,
                )
            elif act == "revoke":
                result = await asyncio.to_thread(
                    core_revoke_privileges, securable_type=securable_type,
                    full_name=full_name, principal=principal, privileges=privileges,
                )
            elif act == "get":
                result = await asyncio.to_thread(
                    core_get_grants, securable_type=securable_type,
                    full_name=full_name, principal=principal,
                )
            elif act == "get_effective":
                result = await asyncio.to_thread(
                    core_get_effective_grants, securable_type=securable_type,
                    full_name=full_name, principal=principal,
                )
            else:
                result = {"error": f"Invalid action '{action}'. Valid: grant, revoke, get, get_effective"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_uc_grants error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 4. UC TAGS TOOL
    # ========================================================================

    @tool
    async def manage_uc_tags(
        action: str,
        object_type: Optional[str] = None,
        full_name: Optional[str] = None,
        column_name: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
        tag_names: Optional[List[str]] = None,
        comment_text: Optional[str] = None,
        catalog_filter: Optional[str] = None,
        tag_name_filter: Optional[str] = None,
        tag_value_filter: Optional[str] = None,
        limit: int = 100,
    ) -> str:
        """Manage Unity Catalog tags and comments for governance.

        action: "set_tags", "unset_tags", "set_comment", "query_table_tags", "query_column_tags".

        - set_tags: object_type (catalog/schema/table/column), full_name, tags (dict of key-value pairs).
        - unset_tags: object_type, full_name, tag_names (list of keys to remove).
        - set_comment: object_type, full_name, comment_text. For columns: also set column_name.
        - query_table_tags: Search tables by tags. catalog_filter?, tag_name_filter?, tag_value_filter?, limit?.
        - query_column_tags: Search columns by tags. Same filters as query_table_tags."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "set_tags":
                result = await asyncio.to_thread(
                    core_set_tags, object_type=object_type, full_name=full_name,
                    tags=tags, column_name=column_name,
                )
            elif act == "unset_tags":
                result = await asyncio.to_thread(
                    core_unset_tags, object_type=object_type, full_name=full_name,
                    tag_names=tag_names, column_name=column_name,
                )
            elif act == "set_comment":
                result = await asyncio.to_thread(
                    core_set_comment, object_type=object_type, full_name=full_name,
                    comment_text=comment_text, column_name=column_name,
                )
            elif act == "query_table_tags":
                data = await asyncio.to_thread(
                    core_query_table_tags, catalog_filter=catalog_filter,
                    tag_name=tag_name_filter, tag_value=tag_value_filter, limit=limit,
                )
                result = {"data": data}
            elif act == "query_column_tags":
                data = await asyncio.to_thread(
                    core_query_column_tags, catalog_filter=catalog_filter,
                    tag_name=tag_name_filter, tag_value=tag_value_filter, limit=limit,
                )
                result = {"data": data}
            else:
                result = {"error": f"Invalid action '{action}'. Valid: set_tags, unset_tags, set_comment, query_table_tags, query_column_tags"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_uc_tags error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 5. VOLUME FILES TOOL
    # ========================================================================

    @tool
    async def manage_volume_files(
        action: str,
        volume_path: str,
        local_path: Optional[str] = None,
        local_destination: Optional[str] = None,
        recursive: bool = False,
        max_results: int = 500,
    ) -> str:
        """Manage files in Unity Catalog Volumes: list, upload, download, delete, mkdir.

        volume_path format: /Volumes/catalog/schema/volume/path/to/file_or_dir

        Actions:
        - list: List files at volume_path. Returns file names, sizes, types.
        - upload: Upload local file/folder to volume. Requires local_path.
        - download: Download file from volume. Requires local_destination.
        - delete: Delete file/directory. recursive=True for non-empty directories.
        - mkdir: Create directory (like mkdir -p). Idempotent."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "list":
                capped = min(max_results, 1000)
                results = await asyncio.to_thread(core_list_volume_files, volume_path, max_results=capped)
                files = [{"name": r.name, "path": r.path, "is_directory": r.is_directory, "file_size": r.file_size} for r in results]
                return json.dumps({"files": files, "count": len(files)}, indent=2, default=str)
            elif act == "upload":
                if not local_path:
                    return json.dumps({"error": "upload requires: local_path"})
                result = await asyncio.to_thread(core_upload_to_volume, local_path=local_path, volume_path=volume_path)
                return json.dumps({"total_files": result.total_files, "successful": result.successful, "failed": result.failed, "success": result.success}, indent=2, default=str)
            elif act == "download":
                if not local_destination:
                    return json.dumps({"error": "download requires: local_destination"})
                result = await asyncio.to_thread(core_download_from_volume, volume_path=volume_path, local_path=local_destination)
                return json.dumps({"volume_path": result.volume_path, "local_path": result.local_path, "success": result.success, "error": result.error}, indent=2, default=str)
            elif act == "delete":
                result = await asyncio.to_thread(core_delete_from_volume, volume_path=volume_path, recursive=recursive)
                return json.dumps({"success": result.success, "files_deleted": result.files_deleted, "error": result.error}, indent=2, default=str)
            elif act == "mkdir":
                await asyncio.to_thread(core_create_volume_directory, volume_path)
                return json.dumps({"volume_path": volume_path, "success": True})
            else:
                return json.dumps({"error": f"Invalid action '{action}'. Valid: list, upload, download, delete, mkdir"})
        except Exception as e:
            logger.error(f"manage_volume_files error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 6. DASHBOARDS TOOL
    # ========================================================================

    @tool
    async def manage_dashboard(
        action: str,
        display_name: Optional[str] = None,
        parent_path: Optional[str] = None,
        serialized_dashboard: Optional[str] = None,
        warehouse_id: Optional[str] = None,
        dashboard_id: Optional[str] = None,
        publish: bool = True,
        embed_credentials: bool = True,
    ) -> str:
        """Manage AI/BI (Lakeview) dashboards: create_or_update, get, list, delete, publish, unpublish.

        CRITICAL: Before creating a dashboard, you MUST:
        1. Call get_table_stats_and_schema() to understand table schemas
        2. Call execute_sql() to TEST every dataset query
        If you skip validation, widgets WILL show errors!

        Actions:
        - create_or_update: Requires display_name, parent_path, serialized_dashboard (JSON string), warehouse_id.
        - get: Requires dashboard_id.
        - list: No params required.
        - delete: Requires dashboard_id. Soft-delete (moves to trash).
        - publish: Requires dashboard_id, warehouse_id.
        - unpublish: Requires dashboard_id."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "create_or_update":
                if not all([display_name, parent_path, serialized_dashboard, warehouse_id]):
                    return json.dumps({"error": "create_or_update requires: display_name, parent_path, serialized_dashboard, warehouse_id"})
                # Handle dict input
                if isinstance(serialized_dashboard, dict):
                    serialized_dashboard = json.dumps(serialized_dashboard)
                result = await asyncio.to_thread(
                    core_create_or_update_dashboard,
                    display_name=display_name, parent_path=parent_path,
                    serialized_dashboard=serialized_dashboard, warehouse_id=warehouse_id,
                    publish=publish,
                )
            elif act == "get":
                result = await asyncio.to_thread(core_get_dashboard, dashboard_id=dashboard_id)
            elif act == "list":
                result = await asyncio.to_thread(core_list_dashboards, page_size=200)
            elif act == "delete":
                result = await asyncio.to_thread(core_trash_dashboard, dashboard_id=dashboard_id)
            elif act == "publish":
                result = await asyncio.to_thread(
                    core_publish_dashboard, dashboard_id=dashboard_id,
                    warehouse_id=warehouse_id, embed_credentials=embed_credentials,
                )
            elif act == "unpublish":
                result = await asyncio.to_thread(core_unpublish_dashboard, dashboard_id=dashboard_id)
            else:
                result = {"error": f"Invalid action '{action}'. Valid: create_or_update, get, list, delete, publish, unpublish"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_dashboard error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 7. CODE EXECUTION TOOL
    # ========================================================================

    @tool
    async def execute_code(
        code: str,
        language: str = "python",
    ) -> str:
        """Execute Python, SQL, or Scala code on Databricks serverless compute.
        No cluster needed. ~30s cold start. Best for batch/one-off tasks.
        For SQL queries, prefer the execute_sql tool instead.

        Returns: {success, output, error, run_id, run_url}."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            result = await asyncio.to_thread(
                core_run_code_on_serverless,
                code=code, language=language, timeout=1800, cleanup=True,
            )
            return json.dumps(result.to_dict(), indent=2, default=str)
        except Exception as e:
            logger.error(f"execute_code error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 8. MODEL SERVING TOOL
    # ========================================================================

    @tool
    async def manage_serving_endpoint(
        action: str,
        name: Optional[str] = None,
        messages: Optional[List[Dict[str, str]]] = None,
        inputs: Optional[Dict[str, Any]] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        limit: int = 50,
    ) -> str:
        """Manage Model Serving endpoints: get status, list all, or query.

        Actions:
        - get: Get endpoint status. Requires name. Returns state (READY/NOT_READY), config, served entities.
        - list: List all endpoints. Optional limit (default 50).
        - query: Query an endpoint. Requires name + messages (for chat/agent endpoints)
          or inputs (for custom pyfunc models).
          messages format: [{"role": "user", "content": "..."}]
          max_tokens, temperature: Optional for chat endpoints."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "get":
                if not name:
                    return json.dumps({"error": "get requires: name"})
                result = await asyncio.to_thread(core_get_serving_endpoint_status, name=name)
            elif act == "list":
                endpoints = await asyncio.to_thread(core_list_serving_endpoints, limit=limit)
                result = {"endpoints": endpoints}
            elif act == "query":
                if not name:
                    return json.dumps({"error": "query requires: name"})
                if not any([messages, inputs]):
                    return json.dumps({"error": "query requires: messages or inputs"})
                result = await asyncio.to_thread(
                    core_query_serving_endpoint, name=name,
                    messages=messages, inputs=inputs,
                    max_tokens=max_tokens, temperature=temperature,
                )
            else:
                result = {"error": f"Invalid action '{action}'. Valid: get, list, query"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_serving_endpoint error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 9. JOBS TOOL
    # ========================================================================

    @tool
    async def manage_jobs(
        action: str,
        job_id: Optional[int] = None,
        name: Optional[str] = None,
        tasks: Optional[List[Dict[str, Any]]] = None,
        tags: Optional[Dict[str, str]] = None,
        schedule: Optional[Dict[str, Any]] = None,
        limit: int = 25,
    ) -> str:
        """Manage Databricks jobs: create, get, list, find_by_name, update, delete.

        Actions:
        - create: Requires name + tasks. Serverless by default. Idempotent (returns existing if same name).
          tasks: [{task_key, notebook_task|spark_python_task|..., environment_key}].
          schedule: {quartz_cron_expression, timezone_id}.
        - get: Requires job_id. Returns full job config.
        - list: Optional name filter and limit. Returns {items: [...]}.
        - find_by_name: Requires name. Returns {job_id}.
        - update: Requires job_id + fields to change.
        - delete: Requires job_id. PERMANENT."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "create":
                # Idempotency: check if job already exists
                existing = await asyncio.to_thread(core_find_job_by_name, name=name)
                if existing is not None:
                    return json.dumps({"job_id": existing, "already_exists": True, "message": f"Job '{name}' already exists with job_id={existing}."})
                result = await asyncio.to_thread(
                    core_create_job, name=name, tasks=tasks, tags=tags, schedule=schedule,
                )
            elif act == "get":
                result = await asyncio.to_thread(core_get_job, job_id=job_id)
            elif act == "list":
                items = await asyncio.to_thread(core_list_jobs, name=name, limit=limit)
                result = {"items": items}
            elif act == "find_by_name":
                jid = await asyncio.to_thread(core_find_job_by_name, name=name)
                result = {"job_id": jid}
            elif act == "update":
                await asyncio.to_thread(core_update_job, job_id=job_id, name=name, tasks=tasks, tags=tags, schedule=schedule)
                result = {"status": "updated", "job_id": job_id}
            elif act == "delete":
                await asyncio.to_thread(core_delete_job, job_id=job_id)
                result = {"status": "deleted", "job_id": job_id}
            else:
                result = {"error": f"Invalid action '{action}'. Valid: create, get, list, find_by_name, update, delete"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_jobs error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 10. JOB RUNS TOOL
    # ========================================================================

    @tool
    async def manage_job_runs(
        action: str,
        job_id: Optional[int] = None,
        run_id: Optional[int] = None,
        notebook_params: Optional[Dict[str, str]] = None,
        timeout: int = 3600,
        limit: int = 25,
    ) -> str:
        """Manage job runs: run_now, get, cancel, list, wait.

        Actions:
        - run_now: Trigger a job run. Requires job_id. Optional notebook_params. Returns {run_id}.
        - get: Get run status. Requires run_id.
        - cancel: Cancel a running job. Requires run_id.
        - list: List runs. Optional job_id filter, limit.
        - wait: Block until run completes. Requires run_id. timeout default 3600s.
          Returns full result with status."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "run_now":
                rid = await asyncio.to_thread(
                    core_run_job_now, job_id=job_id, notebook_params=notebook_params,
                )
                result = {"run_id": rid}
            elif act == "get":
                result = await asyncio.to_thread(core_get_run, run_id=run_id)
            elif act == "cancel":
                await asyncio.to_thread(core_cancel_run, run_id=run_id)
                result = {"status": "cancelled", "run_id": run_id}
            elif act == "list":
                items = await asyncio.to_thread(core_list_runs, job_id=job_id, limit=limit)
                result = {"items": items}
            elif act == "wait":
                r = await asyncio.to_thread(core_wait_for_run, run_id=run_id, timeout=timeout)
                result = r.to_dict() if hasattr(r, "to_dict") else r
            else:
                result = {"error": f"Invalid action '{action}'. Valid: run_now, get, cancel, list, wait"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_job_runs error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 11. PIPELINES (SDP) TOOL
    # ========================================================================

    @tool
    async def manage_pipeline(
        action: str,
        name: Optional[str] = None,
        pipeline_id: Optional[str] = None,
        root_path: Optional[str] = None,
        catalog: Optional[str] = None,
        schema_name: Optional[str] = None,
        workspace_file_paths: Optional[List[str]] = None,
        start_run: bool = False,
        full_refresh: bool = True,
    ) -> str:
        """Manage Spark Declarative Pipelines (Lakeflow): create_or_update, get, delete, find_by_name.

        Actions:
        - create_or_update: Idempotent by name. Requires name, root_path, catalog, schema_name, workspace_file_paths.
          start_run=True triggers run after create. full_refresh=True reprocesses all data.
        - get: Requires pipeline_id. Returns full pipeline config.
        - delete: Requires pipeline_id.
        - find_by_name: Requires name. Returns {found, pipeline_id}.

        root_path: Workspace folder for pipeline files (e.g., /Workspace/Users/me/pipelines).
        workspace_file_paths: List of notebook/file paths to include in pipeline."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "create_or_update":
                if not all([name, root_path, catalog, schema_name, workspace_file_paths]):
                    return json.dumps({"error": "create_or_update requires: name, root_path, catalog, schema_name, workspace_file_paths"})
                r = await asyncio.to_thread(
                    core_create_or_update_pipeline,
                    name=name, root_path=root_path, catalog=catalog,
                    schema=schema_name, workspace_file_paths=workspace_file_paths,
                    start_run=start_run, full_refresh=full_refresh,
                )
                result = r.to_dict() if hasattr(r, "to_dict") else _to_dict(r)
            elif act == "get":
                if not pipeline_id:
                    return json.dumps({"error": "get requires: pipeline_id"})
                r = await asyncio.to_thread(core_get_pipeline, pipeline_id=pipeline_id)
                result = r.as_dict() if hasattr(r, "as_dict") else _to_dict(r)
            elif act == "delete":
                if not pipeline_id:
                    return json.dumps({"error": "delete requires: pipeline_id"})
                await asyncio.to_thread(core_delete_pipeline, pipeline_id=pipeline_id)
                result = {"status": "deleted", "pipeline_id": pipeline_id}
            elif act == "find_by_name":
                if not name:
                    return json.dumps({"error": "find_by_name requires: name"})
                pid = await asyncio.to_thread(core_find_pipeline_by_name, name=name)
                result = {"found": pid is not None, "pipeline_id": pid, "name": name}
            else:
                result = {"error": f"Invalid action '{action}'. Valid: create_or_update, get, delete, find_by_name"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_pipeline error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 12. PIPELINE RUNS TOOL
    # ========================================================================

    @tool
    async def manage_pipeline_run(
        action: str,
        pipeline_id: str,
        full_refresh: bool = False,
        update_id: Optional[str] = None,
        max_results: int = 5,
    ) -> str:
        """Manage pipeline runs: start, stop, get_events.

        Actions:
        - start: Trigger pipeline update. full_refresh=True reprocesses all data.
          Blocks until complete. Returns {update_id, state, success}.
        - stop: Stop a running pipeline.
        - get_events: Get events/logs for debugging. max_results default 5.
          update_id: filter to specific run."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            if act == "start":
                result = await asyncio.to_thread(
                    core_start_update, pipeline_id=pipeline_id,
                    full_refresh=full_refresh, wait=True, timeout=300,
                )
            elif act == "stop":
                await asyncio.to_thread(core_stop_pipeline, pipeline_id=pipeline_id)
                result = {"status": "stopped", "pipeline_id": pipeline_id}
            elif act == "get_events":
                events = await asyncio.to_thread(
                    core_get_pipeline_events, pipeline_id=pipeline_id,
                    max_results=max_results, filter="level in ('ERROR', 'WARN')",
                    update_id=update_id,
                )
                result = {"events": [e.as_dict() if hasattr(e, "as_dict") else vars(e) for e in events]}
            else:
                result = {"error": f"Invalid action '{action}'. Valid: start, stop, get_events"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_pipeline_run error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 13. GENIE TOOL
    # ========================================================================

    @tool
    async def manage_genie(
        action: str,
        display_name: Optional[str] = None,
        table_identifiers: Optional[List[str]] = None,
        warehouse_id: Optional[str] = None,
        description: Optional[str] = None,
        sample_questions: Optional[List[str]] = None,
        space_id: Optional[str] = None,
    ) -> str:
        """Manage Genie Spaces for natural language SQL exploration.

        Actions:
        - create_or_update: Idempotent by name. Requires display_name, table_identifiers.
          warehouse_id auto-detected if omitted. sample_questions: Example questions shown to users.
        - get: Requires space_id. Returns space config.
        - list: List all Genie Spaces.
        - delete: Requires space_id."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            act = action.lower()
            w = get_workspace_client()

            if act == "create_or_update":
                if not display_name:
                    return json.dumps({"error": "create_or_update requires: display_name"})
                if not table_identifiers:
                    return json.dumps({"error": "create_or_update requires: table_identifiers"})
                manager = AgentBricksManager()
                # Auto-detect warehouse
                if not warehouse_id:
                    warehouse_id = manager.get_best_warehouse_id()
                # Check if exists by name
                existing = None
                page_token = None
                while True:
                    response = await asyncio.to_thread(w.genie.list_spaces, page_size=200, page_token=page_token)
                    if response.spaces:
                        for space in response.spaces:
                            if space.title == display_name:
                                existing = space
                                break
                    if existing or not response.next_page_token:
                        break
                    page_token = response.next_page_token

                if existing:
                    await asyncio.to_thread(
                        manager.genie_update, space_id=existing.space_id,
                        display_name=display_name, description=description,
                        warehouse_id=warehouse_id, table_identifiers=table_identifiers,
                        sample_questions=sample_questions,
                    )
                    result = {"space_id": existing.space_id, "display_name": display_name, "operation": "updated"}
                else:
                    r = await asyncio.to_thread(
                        manager.genie_create, display_name=display_name,
                        warehouse_id=warehouse_id, table_identifiers=table_identifiers,
                        description=description,
                    )
                    sid = r.get("space_id", "")
                    if sample_questions and sid:
                        await asyncio.to_thread(manager.genie_add_sample_questions_batch, sid, sample_questions)
                    result = {"space_id": sid, "display_name": display_name, "operation": "created"}

            elif act == "get":
                if not space_id:
                    return json.dumps({"error": "get requires: space_id"})
                space = await asyncio.to_thread(w.genie.get_space, space_id=space_id)
                result = {
                    "space_id": space.space_id, "display_name": space.title or "",
                    "description": space.description or "", "warehouse_id": space.warehouse_id or "",
                }

            elif act == "list":
                spaces = []
                page_token = None
                while True:
                    response = await asyncio.to_thread(w.genie.list_spaces, page_size=200, page_token=page_token)
                    if response.spaces:
                        for space in response.spaces:
                            spaces.append({"space_id": space.space_id, "title": space.title or "", "description": space.description or ""})
                    if not response.next_page_token:
                        break
                    page_token = response.next_page_token
                result = {"spaces": spaces}

            elif act == "delete":
                if not space_id:
                    return json.dumps({"error": "delete requires: space_id"})
                await asyncio.to_thread(w.genie.trash_space, space_id=space_id)
                result = {"success": True, "space_id": space_id}

            else:
                result = {"error": f"Invalid action '{action}'. Valid: create_or_update, get, list, delete"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"manage_genie error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 14. ASK GENIE (HOT PATH -- kept separate for performance)
    # ========================================================================

    @tool
    async def ask_genie(
        space_id: str,
        question: str,
        conversation_id: Optional[str] = None,
    ) -> str:
        """Ask a natural language question to a Genie Space. Returns SQL, results, and explanation.
        Pass conversation_id from a previous response for follow-up questions in the same conversation."""
        from datetime import timedelta
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            w = get_workspace_client()
            if conversation_id:
                genie_msg = await asyncio.to_thread(
                    w.genie.create_message_and_wait,
                    space_id=space_id, conversation_id=conversation_id,
                    content=question, timeout=timedelta(seconds=120),
                )
            else:
                genie_msg = await asyncio.to_thread(
                    w.genie.start_conversation_and_wait,
                    space_id=space_id, content=question,
                    timeout=timedelta(seconds=120),
                )

            result = {
                "question": question,
                "conversation_id": genie_msg.conversation_id,
                "message_id": genie_msg.id,
                "status": str(genie_msg.status.value) if genie_msg.status else "UNKNOWN",
            }

            if genie_msg.attachments:
                for att in genie_msg.attachments:
                    if att.query:
                        result["sql"] = att.query.query or ""
                        result["description"] = att.query.description or ""
                        if att.query.query_result_metadata:
                            result["row_count"] = att.query.query_result_metadata.row_count
                        # Fetch actual data
                        if att.attachment_id:
                            try:
                                data_result = await asyncio.to_thread(
                                    w.genie.get_message_query_result_by_attachment,
                                    space_id=space_id, conversation_id=genie_msg.conversation_id,
                                    message_id=genie_msg.id, attachment_id=att.attachment_id,
                                )
                                if data_result.statement_response:
                                    sr = data_result.statement_response
                                    if sr.manifest and sr.manifest.schema and sr.manifest.schema.columns:
                                        result["columns"] = [c.name for c in sr.manifest.schema.columns]
                                    if sr.result and sr.result.data_array:
                                        result["data"] = sr.result.data_array
                            except Exception:
                                pass
                    if att.text:
                        result["text_response"] = att.text.content or ""

            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"ask_genie error: {e}")
            return json.dumps({"question": question, "status": "ERROR", "error": str(e)})
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 15. COMPUTE / LIST INFRASTRUCTURE TOOL
    # ========================================================================

    @tool
    async def list_compute(resource: str = "clusters") -> str:
        """List compute infrastructure: clusters, warehouses, or serving endpoints.

        resource: "clusters" (all-purpose compute), "warehouses" (SQL warehouses),
                  "serving_endpoints" (model serving).
        Returns list of resources with names, IDs, and states."""
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            res = resource.lower().strip()
            if res == "clusters":
                clusters = await asyncio.to_thread(core_list_clusters)
                result = {"clusters": clusters}
            elif res == "warehouses":
                warehouses = await asyncio.to_thread(core_list_warehouses)
                result = {"warehouses": warehouses}
            elif res == "serving_endpoints":
                endpoints = await asyncio.to_thread(core_list_serving_endpoints, limit=50)
                result = {"endpoints": endpoints}
            else:
                result = {"error": f"Invalid resource '{resource}'. Valid: clusters, warehouses, serving_endpoints"}
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"list_compute error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 16. CURRENT USER TOOL
    # ========================================================================

    @tool
    async def get_current_user() -> str:
        """Get the current Databricks user identity (username/email and workspace home path).
        Useful for constructing paths like /Workspace/Users/<email>/."""
        from databricks_tools_core.auth import get_current_username
        set_databricks_auth(host=WORKSPACE_HOST, token=user_token, force_token=True)
        try:
            username = await asyncio.to_thread(get_current_username)
            home_path = f"/Workspace/Users/{username}/" if username else None
            return json.dumps({"username": username, "home_path": home_path})
        except Exception as e:
            logger.error(f"get_current_user error: {e}")
            return f"Error: {e}"
        finally:
            clear_databricks_auth()

    # ========================================================================
    # 17. DOCUMENT SEARCH TOOL
    # ========================================================================

    @tool
    async def search_documents(query: str) -> str:
        """Search the user's uploaded documents (PDFs) for relevant content.
        Use this when the user asks about their uploaded documents, references a file
        they've shared, or when you need context from their PDF library."""
        from . import documents as doc_store
        # Extract user_id from the token (JWT sub claim)
        import base64, json as _json
        try:
            payload = user_token.split(".")[1] + "=" * 4
            claims = _json.loads(base64.b64decode(payload))
            uid = claims.get("sub", "anonymous")
        except Exception:
            uid = "anonymous"
        results = await doc_store.search_documents_by_query(
            query=query, user_id=uid, user_token=user_token
        )
        if not results:
            return "No relevant documents found. The user may not have uploaded any PDFs yet."
        output = []
        for r in results:
            output.append(f"**{r.get('filename', 'unknown')}** (chunk {r.get('chunk_index', '?')}):\n{r.get('text', '')[:800]}")
        return "\n\n---\n\n".join(output)

    # ========================================================================
    # Return all tools
    # ========================================================================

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
        # Volume Files (1 multi-action)
        manage_volume_files,
        # Dashboards (1 multi-action)
        manage_dashboard,
        # Code Execution (1)
        execute_code,
        # Model Serving (1 multi-action)
        manage_serving_endpoint,
        # Jobs (2 multi-action)
        manage_jobs,
        manage_job_runs,
        # Pipelines (2 multi-action)
        manage_pipeline,
        manage_pipeline_run,
        # Genie (2)
        manage_genie,
        ask_genie,
        # Infrastructure (1)
        list_compute,
        # Identity (1)
        get_current_user,
        # Documents (1)
        search_documents,
    ]
