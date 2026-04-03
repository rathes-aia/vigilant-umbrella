/**
 * client.ts
 * =========
 * Equivalent to: supabase_connect
 *
 * Provides a typed API client for calling the FastAPI backend.
 * Replaces the Supabase JS client with a simple fetch wrapper.
 *
 * Supabase pattern:
 *   const supabase = createClient(url, key)
 *   supabase.from('table').select('col').eq('field', val)
 *
 * Equivalent here:
 *   const result = await apiClient.post<MarginKpiResponse>('/api/kpi/margin', filters)
 *
 * Auth: handled automatically by Databricks Apps reverse proxy.
 * No token management needed in frontend code.
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

async function request<T>(
  method: 'GET' | 'POST' | 'PUT' | 'DELETE',
  path: string,
  body?: unknown,
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    // No Authorization header — Databricks Apps proxy injects it server-side
    body: body ? JSON.stringify(body) : undefined,
  });

  if (!response.ok) {
    const detail = await response.text().catch(() => response.statusText);
    throw new ApiError(response.status, detail);
  }

  return response.json() as Promise<T>;
}

export const apiClient = {
  get:    <T>(path: string)                  => request<T>('GET',    path),
  post:   <T>(path: string, body: unknown)   => request<T>('POST',   path, body),
  put:    <T>(path: string, body: unknown)   => request<T>('PUT',    path, body),
  delete: <T>(path: string)                  => request<T>('DELETE', path),
};

export { ApiError };
