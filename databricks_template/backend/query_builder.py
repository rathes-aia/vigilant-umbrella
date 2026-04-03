"""
query_builder.py
================
SQL query builder helpers — mirrors Supabase's fluent query builder.

Supabase pattern:
    supabase.from('kyp_actual')
        .select('vonb')
        .eq('hierarchy', hierarchy)
        .eq('product', 'NA')
        .eq('year', year)
        .in('month', months)

Equivalent here:
    q = QueryBuilder('kyp_actual')
        .select('SUM(vonb) AS vonb')
        .eq('hierarchy', hierarchy)
        .eq('product', 'NA')
        .eq('year', year)
        .in_('month', months)
    sql, params = q.build()
    rows = execute_sql(sql, params)

This keeps query logic readable and prevents SQL injection via parameterisation.
"""

from typing import Any


class QueryBuilder:
    """
    Fluent SQL query builder.
    Mirrors the Supabase PostgREST query builder interface.
    """

    def __init__(self, table: str, catalog: str = "", schema: str = ""):
        """
        Args:
            table:   Table name, e.g. 'kyp_actual'
            catalog: Unity Catalog name, e.g. 'ac360_gold_dev'
            schema:  Schema name, e.g. 'default'
        """
        if catalog and schema:
            self._table = f"{catalog}.{schema}.{table}"
        elif schema:
            self._table = f"{schema}.{table}"
        else:
            self._table = table

        self._selects: list[str] = []
        self._conditions: list[str] = []
        self._params: dict[str, Any] = {}
        self._order_by: str | None = None
        self._limit: int | None = None
        self._group_by: list[str] = []
        self._param_counter = 0

    def _next_param(self, prefix: str = "p") -> str:
        self._param_counter += 1
        return f"{prefix}_{self._param_counter}"

    # ------------------------------------------------------------------
    # Column selection
    # ------------------------------------------------------------------

    def select(self, *columns: str) -> "QueryBuilder":
        """
        Equivalent to supabase.select('col1, col2')
        Accepts raw SQL expressions: 'SUM(vonb) AS vonb_total'
        """
        self._selects.extend(columns)
        return self

    # ------------------------------------------------------------------
    # Filter methods — mirrors Supabase PostgREST filters
    # ------------------------------------------------------------------

    def eq(self, column: str, value: Any) -> "QueryBuilder":
        """Equivalent to .eq('column', value)"""
        param = self._next_param(column)
        self._conditions.append(f"{column} = :{param}")
        self._params[param] = value
        return self

    def neq(self, column: str, value: Any) -> "QueryBuilder":
        """Equivalent to .neq('column', value)"""
        param = self._next_param(column)
        self._conditions.append(f"{column} != :{param}")
        self._params[param] = value
        return self

    def in_(self, column: str, values: list[Any]) -> "QueryBuilder":
        """
        Equivalent to .in('column', [v1, v2, v3])
        Expands to: column IN (:p_1, :p_2, :p_3)
        """
        params = []
        for v in values:
            param = self._next_param(column)
            self._params[param] = v
            params.append(f":{param}")
        self._conditions.append(f"{column} IN ({', '.join(params)})")
        return self

    def gte(self, column: str, value: Any) -> "QueryBuilder":
        """Equivalent to .gte('column', value)"""
        param = self._next_param(column)
        self._conditions.append(f"{column} >= :{param}")
        self._params[param] = value
        return self

    def lte(self, column: str, value: Any) -> "QueryBuilder":
        """Equivalent to .lte('column', value)"""
        param = self._next_param(column)
        self._conditions.append(f"{column} <= :{param}")
        self._params[param] = value
        return self

    def gt(self, column: str, value: Any) -> "QueryBuilder":
        """Equivalent to .gt('column', value)"""
        param = self._next_param(column)
        self._conditions.append(f"{column} > :{param}")
        self._params[param] = value
        return self

    def lt(self, column: str, value: Any) -> "QueryBuilder":
        """Equivalent to .lt('column', value)"""
        param = self._next_param(column)
        self._conditions.append(f"{column} < :{param}")
        self._params[param] = value
        return self

    def like(self, column: str, pattern: str) -> "QueryBuilder":
        """Equivalent to .like('column', '%pattern%')"""
        param = self._next_param(column)
        self._conditions.append(f"{column} LIKE :{param}")
        self._params[param] = pattern
        return self

    def is_null(self, column: str) -> "QueryBuilder":
        """Equivalent to .is('column', null)"""
        self._conditions.append(f"{column} IS NULL")
        return self

    def not_null(self, column: str) -> "QueryBuilder":
        """Equivalent to .not('column', 'is', null)"""
        self._conditions.append(f"{column} IS NOT NULL")
        return self

    # ------------------------------------------------------------------
    # Aggregation / ordering
    # ------------------------------------------------------------------

    def group_by(self, *columns: str) -> "QueryBuilder":
        self._group_by.extend(columns)
        return self

    def order(self, column: str, descending: bool = False) -> "QueryBuilder":
        direction = "DESC" if descending else "ASC"
        self._order_by = f"{column} {direction}"
        return self

    def limit(self, n: int) -> "QueryBuilder":
        self._limit = n
        return self

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def build(self) -> tuple[str, dict[str, Any]]:
        """
        Returns (sql_string, parameters_dict) ready for execute_sql().
        """
        cols = ", ".join(self._selects) if self._selects else "*"
        sql = f"SELECT {cols} FROM {self._table}"

        if self._conditions:
            sql += " WHERE " + " AND ".join(self._conditions)

        if self._group_by:
            sql += " GROUP BY " + ", ".join(self._group_by)

        if self._order_by:
            sql += f" ORDER BY {self._order_by}"

        if self._limit:
            sql += f" LIMIT {self._limit}"

        return sql, self._params


# ---------------------------------------------------------------------------
# Convenience: raw SQL with named params (for complex queries)
# ---------------------------------------------------------------------------

def raw_sql(statement: str, params: dict[str, Any] | None = None) -> tuple[str, dict[str, Any] | None]:
    """
    Pass-through for complex SQL that can't be expressed with QueryBuilder.
    Use this for JOINs, CTEs, window functions, etc.

    Example:
        sql, params = raw_sql(
            '''
            WITH monthly AS (
                SELECT month, SUM(vonb) AS vonb
                FROM kyp_actual
                WHERE year = :year AND hierarchy = :hierarchy
                GROUP BY month
            )
            SELECT m.month, m.vonb, t.vonb AS target
            FROM monthly m
            LEFT JOIN kyp_target t
              ON m.month = t.month AND t.year = :year
            ''',
            {"year": 2025, "hierarchy": "TH"}
        )
        rows = execute_sql(sql, params)
    """
    return statement, params
