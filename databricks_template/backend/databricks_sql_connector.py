"""
databricks_sql_connector.py
============================
ALTERNATIVE connection strategy using databricks-sql-connector (Thrift-based).

When to use THIS instead of databricks_client.py (SDK Statement Execution):
  - You need DB-API 2.0 / cursor-style access
  - You are running many small, frequent queries (lower per-call overhead)
  - You need fetchmany() / fetchone() streaming for large result sets
  - You want to use pandas cursor.fetchall_arrow() for Arrow format results

When to use databricks_client.py instead:
  - Dashboard aggregation queries (SUM, GROUP BY)
  - Analytical workloads — the SDK Statement Execution API is designed for these
  - You don't want to manage connection lifecycle manually

Install:
    pip install databricks-sql-connector

Reference:
    https://github.com/databricks/databricks-sql-python
    https://github.com/databricks/databricks-sql-python/blob/main/docs/parameters.md
    https://apps-cookbook.dev/docs/fastapi/building_endpoints/tables_read/
"""

import os
import logging
from contextlib import contextmanager
from typing import Any, Generator

from databricks import sql as dbsql
from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)


def _get_connection_params() -> dict:
    """
    Resolve connection parameters from the environment.
    Works the same way as WorkspaceClient() credential resolution:
      - Databricks Apps: reads X-Forwarded-Access-Token (injected by platform)
      - Local:           reads ~/.databrickscfg [DEFAULT]
      - CI/CD:           reads DATABRICKS_HOST + DATABRICKS_TOKEN
    """
    w = WorkspaceClient()
    return {
        "server_hostname": w.config.host.replace("https://", ""),
        "http_path":       os.environ.get("SQL_HTTP_PATH", ""),  # warehouse HTTP path
        "access_token":    w.config.token,
    }


@contextmanager
def get_cursor() -> Generator:
    """
    Context manager that yields a cursor for executing SQL.

    Usage:
        with get_cursor() as cursor:
            cursor.execute(
                "SELECT vonb FROM kyp_actual WHERE hierarchy = %(h)s",
                parameters={"h": "TH"}
            )
            rows = cursor.fetchall()

    Reference: https://github.com/databricks/databricks-sql-python/blob/main/examples/query_execute.py
    """
    params = _get_connection_params()
    with dbsql.connect(**params) as conn:
        with conn.cursor() as cursor:
            yield cursor


def execute_sql(
    statement: str,
    parameters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Execute SQL using the sql-connector cursor interface.

    Named parameter style — use :param_name in the SQL string:
        SELECT vonb FROM kyp_actual WHERE hierarchy = :h AND year = :y

    Dict parameter style — use %(param)s in the SQL string:
        SELECT vonb FROM kyp_actual WHERE hierarchy = %(h)s AND year = %(y)s

    Both styles prevent SQL injection by sending parameters separately
    to Databricks Runtime (native parameter binding).

    Reference:
        https://github.com/databricks/databricks-sql-python/blob/main/docs/parameters.md
    """
    with get_cursor() as cursor:
        cursor.execute(statement, parameters=parameters)
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        return [dict(zip(columns, row)) for row in rows]


def execute_sql_arrow(statement: str, parameters: dict[str, Any] | None = None):
    """
    Execute SQL and return results as Apache Arrow table.
    Use for large result sets — more efficient than fetching as Python dicts.

    Returns: pyarrow.Table

    Reference: https://github.com/databricks/databricks-sql-python
    """
    with get_cursor() as cursor:
        cursor.execute(statement, parameters=parameters)
        return cursor.fetchall_arrow()


def execute_sql_pandas(statement: str, parameters: dict[str, Any] | None = None):
    """
    Execute SQL and return results as a pandas DataFrame.

    Returns: pandas.DataFrame

    Reference: https://github.com/databricks/databricks-sql-python
    """
    with get_cursor() as cursor:
        cursor.execute(statement, parameters=parameters)
        return cursor.fetchall_arrow().to_pandas()
