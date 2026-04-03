/**
 * useKpi.ts
 * =========
 * React hooks that wrap the fetch functions with loading/error state.
 * Equivalent to how Supabase queries were called inside useEffect hooks.
 *
 * Usage in a component:
 *   const { data, loading, error } = useMarginKpi(filters);
 *   if (loading) return <Spinner />;
 *   if (error)   return <ErrorBanner message={error} />;
 *   return <MarginTile data={data} />;
 */

import { useState, useEffect, useRef } from 'react';
import { DashboardFilters, MarginKpiData, MonthlyTrendData } from './kpi';
import { fetchMarginKpi, fetchMonthlyTrend } from './kpi';
import { ApiError } from './client';

interface QueryState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

/**
 * Generic hook factory.
 * Takes a fetch function and returns loading/error/data state.
 * Handles cancellation on unmount or filter change.
 */
function useQuery<T>(
  fetchFn: (filters: DashboardFilters) => Promise<T>,
  filters: DashboardFilters,
  deps: unknown[] = [],
): QueryState<T> {
  const [state, setState] = useState<QueryState<T>>({
    data: null,
    loading: true,
    error: null,
  });

  // Use a ref to track if the component is still mounted
  const cancelledRef = useRef(false);

  useEffect(() => {
    cancelledRef.current = false;
    setState(s => ({ ...s, loading: true, error: null }));

    fetchFn(filters)
      .then(data => {
        if (!cancelledRef.current) {
          setState({ data, loading: false, error: null });
        }
      })
      .catch((err: unknown) => {
        if (!cancelledRef.current) {
          const message = err instanceof ApiError
            ? `API Error ${err.status}: ${err.message}`
            : (err as Error).message;
          setState({ data: null, loading: false, error: message });
        }
      });

    return () => { cancelledRef.current = true; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(filters), ...deps]);

  return state;
}

// ---------------------------------------------------------------------------
// Typed hooks per endpoint
// ---------------------------------------------------------------------------

export function useMarginKpi(filters: DashboardFilters) {
  return useQuery<MarginKpiData>(fetchMarginKpi, filters);
}

export function useMonthlyTrend(filters: DashboardFilters) {
  return useQuery<MonthlyTrendData>(fetchMonthlyTrend, filters);
}

// ---------------------------------------------------------------------------
// TEMPLATE: Add more hooks following this pattern
// ---------------------------------------------------------------------------

// export function useVonbKpi(filters: DashboardFilters) {
//   return useQuery<VonbKpiData>(fetchVonbKpi, filters);
// }
