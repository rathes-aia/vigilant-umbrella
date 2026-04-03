"""
models.py
=========
Pydantic models for request bodies and response shapes.
Equivalent to Supabase TypeScript types/interfaces.

Pattern:
  - Request models  → what the frontend sends to the API
  - Response models → what the API returns to the frontend
  - Internal models → intermediate types used in query calculations
"""

from pydantic import BaseModel
from typing import Any


# ---------------------------------------------------------------------------
# Request models — what the frontend POSTs to the API
# ---------------------------------------------------------------------------

class DashboardFilterRequest(BaseModel):
    """
    Equivalent to DashboardFilterState in the Supabase frontend.
    All dashboard endpoints accept this as the request body.
    """
    hierarchy: str          # e.g. "TH", "TH.BKK", "TH.BKK.D01"
    year: int               # e.g. 2025
    months: list[int]       # e.g. [1, 2, 3] for Q1 or [1..12] for YTD
    period: str             # "YTD" | "MTD" | "QTD"
    target_type: str        # e.g. "BUDGET" | "FORECAST"
    product: str = "NA"     # default "NA" for all products


class TargetSubmitRequest(BaseModel):
    """Request body for submitting a target."""
    district_id: str
    metric: str             # "vonb" | "anp"
    period: str             # "2025-Q2" | "2025-04"
    target_value: float
    target_type: str        # "BUDGET" | "FORECAST"


# ---------------------------------------------------------------------------
# Response models — what the API returns to the frontend
# ---------------------------------------------------------------------------

class KpiValue(BaseModel):
    """A single KPI value with optional comparison metrics."""
    actual: float | None = None
    target: float | None = None
    last_month: float | None = None
    last_year: float | None = None
    attainment_pct: float | None = None
    vs_last_month_pct: float | None = None
    vs_last_year_pct: float | None = None


class MarginKpiResponse(BaseModel):
    """
    Equivalent to MarginKpiData in the Supabase codebase.
    Returned by GET /api/kpi/margin.
    """
    vonb_margin: KpiValue
    anp_margin: KpiValue
    forecast_margin: float | None = None


class MonthlyTrendRow(BaseModel):
    month: int
    actual: float | None = None
    target: float | None = None
    last_year: float | None = None


class MonthlyTrendResponse(BaseModel):
    rows: list[MonthlyTrendRow]


class GenericKpiResponse(BaseModel):
    """
    Flexible response for simple KPI endpoints.
    Use when the response shape varies per metric.
    """
    data: dict[str, Any]


# ---------------------------------------------------------------------------
# Internal calculation models
# ---------------------------------------------------------------------------

class MarginInputRow(BaseModel):
    """Raw row returned from kyp_actual / kyp_target for margin calculation."""
    vonb: float | None = None
    anp: float | None = None
