"""
routes/kpi.py
=============
FastAPI route handlers for KPI endpoints.

Equivalent to: Supabase fetchMarginKpiData(), fetchVonbKpiData(), etc.

Pattern for each endpoint:
  1. Receive DashboardFilterRequest from frontend
  2. Build SQL queries using QueryBuilder (or raw_sql for complex ones)
  3. Execute queries (single or parallel via execute_sql_many)
  4. Calculate / aggregate results
  5. Return typed response model

The SQL lives HERE — not in the frontend. This is the key architectural
difference from Supabase where queries were built on the client side.
"""

import logging
from fastapi import APIRouter, Request, HTTPException

from databricks_client import execute_sql, execute_sql_many
from query_builder import QueryBuilder, raw_sql
from models import DashboardFilterRequest, MarginKpiResponse, KpiValue, MonthlyTrendResponse, MonthlyTrendRow
from cache import cached

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/kpi", tags=["kpi"])

# Unity Catalog coordinates — adjust to your workspace
CATALOG = "ac360_gold_dev"
SCHEMA  = "default"


# ---------------------------------------------------------------------------
# Helper: build a QueryBuilder pre-loaded with common dashboard filters
# ---------------------------------------------------------------------------

def base_query(table: str, filters: DashboardFilterRequest) -> QueryBuilder:
    """
    Equivalent to the repeated .eq('hierarchy', ...).eq('product', ...) pattern
    in every Supabase query. Centralises the common filter application.
    """
    return (
        QueryBuilder(table, catalog=CATALOG, schema=SCHEMA)
        .eq("hierarchy", filters.hierarchy)
        .eq("product", filters.product)
        .eq("year", filters.year)
        .in_("month", filters.months)
    )


# ---------------------------------------------------------------------------
# Margin KPI
# Equivalent to: fetchMarginKpiData() in the Supabase codebase
# ---------------------------------------------------------------------------

@router.post("/margin", response_model=MarginKpiResponse)
async def get_margin_kpi(filters: DashboardFilterRequest, request: Request):
    """
    Fetches VONB and ANP actuals + targets for margin calculation.

    Supabase equivalent:
        Promise.all([
            supabase.from('kyp_actual').select('vonb').eq(...),
            supabase.from('kyp_actual').select('anp').eq(...),
            supabase.from('kyp_target').select('vonb').eq(...).eq('targetType', targetType),
            ...
        ])
    """
    try:
        target_type = filters.target_type

        # Build all 8 queries that Supabase ran in parallel
        # Each tuple is (sql, params)
        vonb_act_q   = base_query("kyp_actual", filters).select("SUM(vonb) AS vonb").build()
        anp_act_q    = base_query("kyp_actual", filters).select("SUM(anp) AS anp").build()
        vonb_tgt_q   = (base_query("kyp_target", filters)
                        .eq("target_type", target_type)
                        .select("SUM(vonb) AS vonb")
                        .build())
        anp_tgt_q    = (base_query("kyp_target", filters)
                        .eq("target_type", target_type)
                        .select("SUM(anp) AS anp")
                        .build())

        # Last month comparison — adjust month range in filters upstream
        # Here we assume filters carries last_month_year and last_month_range
        # Fill in based on your actual filter resolution logic
        vonb_lm_q    = base_query("kyp_actual", filters).select("SUM(vonb) AS vonb").build()
        anp_lm_q     = base_query("kyp_actual", filters).select("SUM(anp) AS anp").build()

        # Last year — same months, year - 1
        vonb_ly_sql, vonb_ly_params = (
            QueryBuilder("kyp_actual", catalog=CATALOG, schema=SCHEMA)
            .eq("hierarchy", filters.hierarchy)
            .eq("product", filters.product)
            .eq("year", filters.year - 1)
            .in_("month", filters.months)
            .select("SUM(vonb) AS vonb")
            .build()
        )
        anp_ly_sql, anp_ly_params = (
            QueryBuilder("kyp_actual", catalog=CATALOG, schema=SCHEMA)
            .eq("hierarchy", filters.hierarchy)
            .eq("product", filters.product)
            .eq("year", filters.year - 1)
            .in_("month", filters.months)
            .select("SUM(anp) AS anp")
            .build()
        )

        # Execute all queries concurrently — equivalent to Promise.all()
        results = await execute_sql_many([
            vonb_act_q,
            anp_act_q,
            vonb_tgt_q,
            anp_tgt_q,
            vonb_lm_q,
            anp_lm_q,
            (vonb_ly_sql, vonb_ly_params),
            (anp_ly_sql,  anp_ly_params),
        ])

        vonb_act, anp_act, vonb_tgt, anp_tgt, vonb_lm, anp_lm, vonb_ly, anp_ly = results

        # Extract scalar values from single-row results
        def scalar(rows: list[dict], col: str) -> float:
            return float(rows[0][col]) if rows and rows[0].get(col) is not None else 0.0

        vonb_actual_val  = scalar(vonb_act, "vonb")
        anp_actual_val   = scalar(anp_act,  "anp")
        vonb_target_val  = scalar(vonb_tgt, "vonb")
        anp_target_val   = scalar(anp_tgt,  "anp")
        vonb_lm_val      = scalar(vonb_lm,  "vonb")
        anp_lm_val       = scalar(anp_lm,   "anp")
        vonb_ly_val      = scalar(vonb_ly,  "vonb")
        anp_ly_val       = scalar(anp_ly,   "anp")

        # Calculate margin = VONB / ANP
        def margin_pct(vonb: float, anp: float) -> float | None:
            return round((vonb / anp) * 100, 2) if anp else None

        return MarginKpiResponse(
            vonb_margin=KpiValue(
                actual=vonb_actual_val,
                target=vonb_target_val,
                last_month=vonb_lm_val,
                last_year=vonb_ly_val,
                attainment_pct=margin_pct(vonb_actual_val, vonb_target_val),
                vs_last_month_pct=margin_pct(vonb_actual_val - vonb_lm_val, vonb_lm_val),
                vs_last_year_pct=margin_pct(vonb_actual_val - vonb_ly_val, vonb_ly_val),
            ),
            anp_margin=KpiValue(
                actual=anp_actual_val,
                target=anp_target_val,
                last_month=anp_lm_val,
                last_year=anp_ly_val,
                attainment_pct=margin_pct(anp_actual_val, anp_target_val),
            ),
            forecast_margin=margin_pct(vonb_actual_val, anp_actual_val),
        )

    except Exception as e:
        logger.error(f"Error in get_margin_kpi: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# Monthly Trend
# Equivalent to: fetchMonthlyTrendData() in the Supabase codebase
# ---------------------------------------------------------------------------

@router.post("/monthly-trend", response_model=MonthlyTrendResponse)
async def get_monthly_trend(filters: DashboardFilterRequest, request: Request):
    """
    Returns month-by-month actuals and targets for the trend chart.

    Single SQL with GROUP BY replaces multiple Supabase queries.
    This is more efficient than the Supabase pattern of fetching per-month.
    """
    try:
        # Single query with GROUP BY — more efficient than Supabase's per-row approach
        sql, params = raw_sql(
            f"""
            SELECT
                a.month,
                SUM(a.vonb)  AS actual,
                SUM(t.vonb)  AS target,
                SUM(ly.vonb) AS last_year
            FROM {CATALOG}.{SCHEMA}.kyp_actual a
            LEFT JOIN {CATALOG}.{SCHEMA}.kyp_target t
                ON  a.hierarchy  = t.hierarchy
                AND a.month      = t.month
                AND a.year       = t.year
                AND t.target_type = :target_type
            LEFT JOIN {CATALOG}.{SCHEMA}.kyp_actual ly
                ON  a.hierarchy = ly.hierarchy
                AND a.month     = ly.month
                AND ly.year     = :last_year
                AND ly.product  = :product
            WHERE a.hierarchy = :hierarchy
              AND a.product   = :product
              AND a.year      = :year
              AND a.month     IN ({','.join(str(m) for m in filters.months)})
            GROUP BY a.month
            ORDER BY a.month
            """,
            {
                "hierarchy":   filters.hierarchy,
                "product":     filters.product,
                "year":        filters.year,
                "last_year":   filters.year - 1,
                "target_type": filters.target_type,
            }
        )

        rows = execute_sql(sql, params)

        return MonthlyTrendResponse(
            rows=[
                MonthlyTrendRow(
                    month=int(r["month"]),
                    actual=float(r["actual"]) if r.get("actual") is not None else None,
                    target=float(r["target"]) if r.get("target") is not None else None,
                    last_year=float(r["last_year"]) if r.get("last_year") is not None else None,
                )
                for r in rows
            ]
        )

    except Exception as e:
        logger.error(f"Error in get_monthly_trend: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# TEMPLATE: Add more KPI endpoints following this pattern
# ---------------------------------------------------------------------------

# @router.post("/vonb", response_model=...)
# async def get_vonb_kpi(filters: DashboardFilterRequest, request: Request):
#     """Equivalent to fetchVonbKpiData()"""
#     q = base_query("kyp_actual", filters).select("SUM(vonb) AS vonb")
#     sql, params = q.build()
#     rows = execute_sql(sql, params)
#     ...

# @router.post("/agent-performance", response_model=...)
# async def get_agent_performance(filters: DashboardFilterRequest, request: Request):
#     """Equivalent to fetchAgentPerformanceData()"""
#     sql, params = raw_sql("SELECT ... FROM ... JOIN ... WHERE ...", {...})
#     rows = execute_sql(sql, params)
#     ...
