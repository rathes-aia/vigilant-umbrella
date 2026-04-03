"""
databricks_client.py
====================
Equivalent to: supabase_connect

Two connection strategies — choose based on workload type:

  STRATEGY 1: WorkspaceClient + Statement Execution API  (this file, default)
    - Best for: dashboard reads, aggregations, analytical queries on Delta tables
    - Uses: Databricks SDK WorkspaceClient → /api/2.0/sql/statements
    - Auth: automatic via Databricks Apps token injection or ~/.databrickscfg
    - No connection pool needed — each call is a stateless HTTP request
    - Reference: https://github.com/databricks/databricks-sdk-py

  STRATEGY 2: databricks-sql-connector (see databricks_sql_connector.py)
    - Best for: frequent small queries, cursor-style access, lower overhead
    - Uses: databricks-sql-connector (Thrift-based, DB-API 2.0 compliant)
    - Reference: https://github.com/databricks/databricks-sql-python

Auth resolution order (automatic, no code changes per environment):
  Production (Databricks Apps) → X-Forwarded-Access-Token injected by platform
  Local development            → ~/.databrickscfg [DEFAULT] profile
  CI/CD                        → DATABRICKS_HOST + DATABRICKS_TOKEN env vars
"""

import os
import logging
import asyncio
from typing import Any
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState, StatementParameterListItem

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Singleton WorkspaceClient — equivalent to Supabase's getSupabaseClient()
# Reference: https://github.com/databricks/databricks-sdk-py
# ---------------------------------------------------------------------------

_client: WorkspaceClient | None = None


def get_databricks_client() -> WorkspaceClient:
    """
    Returns a singleton WorkspaceClient.
    Equivalent to Supabase's getSupabaseClient().

    No credentials needed — resolved automatically:
      - Databricks Apps: reads X-Forwarded-Access-Token from request headers
      - Local:           reads ~/.databrickscfg [DEFAULT]
      - CI/CD:           reads DATABRICKS_HOST + DATABRICKS_TOKEN env vars
    """
    global _client
    if _client is None:
        _client = WorkspaceClient()
    return _client


# ---------------------------------------------------------------------------
# Core SQL execution — equivalent to supabase.from().select().eq()...
# ---------------------------------------------------------------------------

def execute_sql(
    statement: str,
    parameters: dict[str, Any] | None = None,
    timeout: str = "30s",
) -> list[dict[str, Any]]:
    """
    Execute a SQL statement and return rows as a list of dicts.

    Equivalent to:
        const { data } = await supabase.from('table').select('col').eq('field', val)

    Args:
        statement:  SQL string with :param_name placeholders (never string interpolation)
        parameters: Dict of named parameters — prevents SQL injection
        timeout:    Synchronous wait timeout

    Returns:
        [{"col1": val, "col2": val}, ...]

    Example:
        rows = execute_sql(
            "SELECT SUM(vonb) AS vonb FROM kyp_actual WHERE hierarchy = :h AND year = :y",
            {"h": "TH", "y": 2025}
        )

    Reference:
        https://github.com/databricks/databricks-sdk-py
        https://docs.databricks.com/en/sql/language-manual/sql-ref-parameters.html
    """
    w = get_databricks_client()
    warehouse_id = os.environ.get("SQL_WAREHOUSE_ID", "")
    if not warehouse_id:
        raise RuntimeError("SQL_WAREHOUSE_ID environment variable is not set")

    named_params = None
    if parameters:
        named_params = [
            StatementParameterListItem(name=k, value=str(v))
            for k, v in parameters.items()
        ]

    result = w.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=statement,
        parameters=named_params,
        wait_timeout=timeout,
    )

    if result.status.state == StatementState.FAILED:
        raise RuntimeError(f"SQL execution failed: {result.status.error.message}")

    if not result.result or not result.result.data_array:
        return []

    columns = [col.name for col in result.manifest.schema.columns]
    return [dict(zip(columns, row)) for row in result.result.data_array]


async def execute_sql_many(
    statements: list[tuple[str, dict[str, Any] | None]],
) -> list[list[dict[str, Any]]]:
    """
    Execute multiple SQL statements concurrently.

    Equivalent to Supabase's:
        const [res1, res2, res3] = await Promise.all([query1, query2, query3])

    Uses asyncio threadpool — each statement runs in its own thread concurrently,
    matching Supabase's Promise.all parallel behaviour.

    Args:
        statements: List of (sql, params) tuples — order preserved in results

    Returns:
        List of row-lists in the same order as input statements

    Example:
        vonb_rows, anp_rows = await execute_sql_many([
            ("SELECT SUM(vonb) AS vonb FROM kyp_actual WHERE year = :y", {"y": 2025}),
            ("SELECT SUM(anp)  AS anp  FROM kyp_actual WHERE year = :y", {"y": 2025}),
        ])

    Reference: https://github.com/Paldom/databricks-apps-fastapi-starter
    """
    loop = asyncio.get_event_loop()
    tasks = [
        loop.run_in_executor(None, lambda s=sql, p=params: execute_sql(s, p))
        for sql, params in statements
    ]
    return await asyncio.gather(*tasks)
