/**
 * kpi.ts
 * ======
 * Equivalent to: query_mapping (fetchMarginKpiData, fetchVonbKpiData, etc.)
 *
 * Key differences from the Supabase version:
 *
 * SUPABASE (frontend builds + executes queries):
 *   const [vonbRes, anpRes] = await Promise.all([
 *     supabase.from('kyp_actual').select('vonb').eq('hierarchy', h)...,
 *     supabase.from('kyp_actual').select('anp').eq('hierarchy', h)...,
 *   ])
 *
 * FASTAPI + DATABRICKS (frontend calls an endpoint, backend does the work):
 *   const data = await fetchMarginKpi(filters)
 *   // SQL lives in backend/routes/kpi.py — not here
 *
 * The frontend no longer knows about tables, columns, or SQL.
 * It only knows about typed request/response shapes.
 */

import { apiClient } from './client';

// ---------------------------------------------------------------------------
// Shared filter type — mirrors DashboardFilterRequest in backend/models.py
// ---------------------------------------------------------------------------

export interface DashboardFilters {
  hierarchy: string;       // e.g. "TH", "TH.BKK", "TH.BKK.D01"
  year: number;            // e.g. 2025
  months: number[];        // e.g. [1, 2, 3] for Q1 or [1..12] for YTD
  period: 'YTD' | 'MTD' | 'QTD';
  target_type: string;     // "BUDGET" | "FORECAST"
  product?: string;        // default "NA"
}

// ---------------------------------------------------------------------------
// Response types — mirror response models in backend/models.py
// ---------------------------------------------------------------------------

export interface KpiValue {
  actual: number | null;
  target: number | null;
  last_month: number | null;
  last_year: number | null;
  attainment_pct: number | null;
  vs_last_month_pct: number | null;
  vs_last_year_pct: number | null;
}

export interface MarginKpiData {
  vonb_margin: KpiValue;
  anp_margin: KpiValue;
  forecast_margin: number | null;
}

export interface MonthlyTrendRow {
  month: number;
  actual: number | null;
  target: number | null;
  last_year: number | null;
}

export interface MonthlyTrendData {
  rows: MonthlyTrendRow[];
}

// ---------------------------------------------------------------------------
// Fetch functions — equivalent to fetchMarginKpiData(), fetchVonbKpiData() etc.
// ---------------------------------------------------------------------------

/**
 * Equivalent to: fetchMarginKpiData(filters)
 * SQL logic moved to: backend/routes/kpi.py → get_margin_kpi()
 */
export async function fetchMarginKpi(filters: DashboardFilters): Promise<MarginKpiData> {
  return apiClient.post<MarginKpiData>('/api/kpi/margin', filters);
}

/**
 * Equivalent to: fetchMonthlyTrendData(filters)
 * SQL logic moved to: backend/routes/kpi.py → get_monthly_trend()
 */
export async function fetchMonthlyTrend(filters: DashboardFilters): Promise<MonthlyTrendData> {
  return apiClient.post<MonthlyTrendData>('/api/kpi/monthly-trend', filters);
}

// ---------------------------------------------------------------------------
// TEMPLATE: Add more fetch functions following this pattern
// ---------------------------------------------------------------------------

// export async function fetchVonbKpi(filters: DashboardFilters): Promise<VonbKpiData> {
//   return apiClient.post<VonbKpiData>('/api/kpi/vonb', filters);
// }

// export async function fetchAgentPerformance(filters: DashboardFilters): Promise<AgentPerformanceData> {
//   return apiClient.post<AgentPerformanceData>('/api/kpi/agent-performance', filters);
// }
