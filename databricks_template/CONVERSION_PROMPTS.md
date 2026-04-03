# Supabase → FastAPI + Databricks Conversion Prompts

These prompts are designed to be given to an AI assistant (Claude, GPT-4, etc.)
along with the relevant source file. Each prompt targets a specific conversion task.

---

## PROMPT 1 — Convert Supabase Connection to Databricks Client

Use this when converting `supabase_connect.ts` or any file that initialises the Supabase client.

```
I am migrating a web application from Supabase to FastAPI + Databricks DBSQL (Delta Lake).

Here is the Supabase connection file:
[PASTE supabase_connect FILE HERE]

Convert this to use the Databricks Python SDK WorkspaceClient.
Follow these rules:
1. Use a singleton pattern equivalent to getSupabaseClient()
2. The client should use WorkspaceClient() with no explicit credentials — auth
   is resolved automatically via Databricks Apps token injection in production
   and ~/.databrickscfg in local development
3. Wrap statement execution in an execute_sql(statement, parameters) helper
   that returns List[Dict] (list of row dicts)
4. Use named parameters (:param_name) in SQL strings — never string interpolation
5. Add an execute_sql_many() async function for running multiple queries
   concurrently (equivalent to Promise.all)

Reference the boilerplate in databricks_template/backend/databricks_client.py
as the target pattern.
```

---

## PROMPT 2 — Convert a Supabase Query Function to a FastAPI Endpoint

Use this when converting files like `query_mapping.ts` that contain fetch functions
with `.from().select().eq().in()` chains.

```
I am migrating a web application from Supabase to FastAPI + Databricks DBSQL.

Here is the Supabase query function to convert:
[PASTE THE SPECIFIC FUNCTION e.g. fetchMarginKpiData HERE]

Convert this into:
1. A FastAPI POST endpoint in backend/routes/kpi.py
   - Accept a DashboardFilterRequest body (see backend/models.py)
   - Use QueryBuilder from backend/query_builder.py for simple queries
   - Use raw_sql() for complex queries with JOINs or CTEs
   - Execute parallel queries using execute_sql_many() instead of Promise.all()
   - Return a typed Pydantic response model

2. A TypeScript fetch function in frontend/api/kpi.ts
   - Accept DashboardFilters as argument
   - Call apiClient.post<ResponseType>('/api/kpi/endpoint-name', filters)
   - Remove all Supabase query builder logic — SQL now lives in the backend only

3. A React hook in frontend/api/useKpi.ts
   - Wrap the fetch function with loading/error/data state
   - Handle cancellation on unmount

Mapping rules:
  supabase.from('table')           → QueryBuilder('table', catalog='...', schema='...')
  .select('col')                   → .select('SUM(col) AS col')  [add aggregation if needed]
  .eq('field', value)              → .eq('field', value)
  .in('field', [v1, v2])          → .in_('field', [v1, v2])
  .gte('field', value)             → .gte('field', value)
  Promise.all([q1, q2, q3])       → await execute_sql_many([(sql1,p1), (sql2,p2)])
  throwIfAnyQueryFailed(results)   → raise HTTPException(500, detail=str(e)) in except block
  result.data                      → rows returned from execute_sql()

Reference boilerplate:
  backend/databricks_client.py
  backend/query_builder.py
  backend/routes/kpi.py
  frontend/api/kpi.ts
  frontend/api/useKpi.ts
```

---

## PROMPT 3 — Convert Supabase Types/Interfaces to Pydantic Models

Use this when converting TypeScript type files or Supabase database type definitions.

```
I am migrating a web application from Supabase to FastAPI + Databricks DBSQL.

Here are the TypeScript types / Supabase generated types used in the frontend:
[PASTE TYPES HERE]

Convert these into:
1. Pydantic BaseModel classes in backend/models.py
   - Request models (what the frontend sends) — named *Request
   - Response models (what the API returns) — named *Response
   - Use float | None for nullable numeric fields
   - Use str | None for nullable string fields

2. TypeScript interfaces in frontend/api/kpi.ts (or a new types.ts file)
   - Mirror the Pydantic response models exactly
   - These replace the Supabase generated database types

Rules:
  Supabase nullable column    → field: type | None = None   (Python)
                              → field: type | null           (TypeScript)
  Supabase .data return type  → List[Dict] from execute_sql, then mapped to response model
  Supabase error type         → HTTPException in FastAPI, ApiError in frontend client
```

---

## PROMPT 4 — Convert Parallel Supabase Queries to Concurrent SQL

Use this specifically when the Supabase code uses Promise.all with multiple queries.

```
I am migrating a web application from Supabase to FastAPI + Databricks DBSQL.

Here is a function that uses Promise.all to run multiple Supabase queries in parallel:
[PASTE FUNCTION HERE]

Convert the parallel queries using one of these two approaches:

APPROACH A — execute_sql_many (keep as separate queries, run concurrently):
  Use when each query fetches different columns/tables that cannot be JOINed.
  results = await execute_sql_many([(sql1, params1), (sql2, params2), ...])
  val1, val2, ... = results

APPROACH B — single SQL with JOIN or GROUP BY (preferred when possible):
  Use when the parallel queries fetch from the same table with different filters.
  Combine into one SQL statement using CASE WHEN, GROUP BY, or CTEs.
  This is more efficient — 1 warehouse query instead of N.

  Example: instead of 8 separate queries for vonb/anp actual/target/lm/ly,
  write one SQL:
    SELECT
      SUM(CASE WHEN type='actual' AND year=:year THEN vonb END) AS vonb_actual,
      SUM(CASE WHEN type='target' AND year=:year THEN vonb END) AS vonb_target,
      SUM(CASE WHEN type='actual' AND year=:year-1 THEN vonb END) AS vonb_ly,
      ...
    FROM kyp_fact
    WHERE hierarchy = :hierarchy AND product = :product

Choose Approach B wherever the queries are on the same table.
Use Approach A only when queries span different tables that cannot be joined.
```

---

## PROMPT 5 — Convert Supabase Auth to Databricks Apps Auth

Use this when converting any file that handles authentication, sessions, or user identity.

```
I am migrating a web application from Supabase to FastAPI + Databricks DBSQL.

Here is the Supabase auth code:
[PASTE AUTH CODE HERE]

Replace with Databricks Apps authentication model:

FRONTEND:
- Remove all Supabase auth imports (createClient, signIn, signOut, getSession)
- Remove all auth state management (useUser, useSession hooks)
- Auth is handled entirely by the Databricks Apps reverse proxy
- The user is always authenticated before any request reaches the frontend
- No login page needed — Databricks SSO handles it

BACKEND:
- Remove any JWT verification or session validation code
- Read the authenticated user from request headers:
    user_email = request.headers.get("X-Forwarded-User", "unknown")
    user_token = request.headers.get("X-Forwarded-Access-Token", "")
- WorkspaceClient() automatically picks up X-Forwarded-Access-Token
- For role/permission checks, use Databricks groups via WorkspaceClient().groups.list()

RESULT:
- Zero auth code in the frontend
- One line to get user identity in each backend endpoint
- Unity Catalog enforces data permissions automatically per user
```

---

## PROMPT 6 — Convert Supabase Real-time Subscriptions

Use this when the Supabase code uses `.subscribe()` or real-time channels.

```
I am migrating a web application from Supabase to FastAPI + Databricks DBSQL.

Here is Supabase real-time subscription code:
[PASTE SUBSCRIPTION CODE HERE]

Databricks DBSQL does not support real-time subscriptions.
Replace with one of these patterns:

OPTION A — Polling (simplest, recommended for dashboards):
  Replace the subscription with a polling interval in the React component:
    useEffect(() => {
      const interval = setInterval(() => {
        fetchData(filters).then(setData);
      }, 60_000); // poll every 60 seconds
      return () => clearInterval(interval);
    }, [filters]);

OPTION B — Manual refresh button:
  Remove real-time entirely. Add a "Refresh" button that re-calls the fetch function.
  Suitable when data changes infrequently (batch pipeline cadence).

OPTION C — Server-Sent Events (SSE) for near-real-time:
  If truly near-real-time is needed, implement SSE in FastAPI:
    @app.get("/api/stream/kpi")
    async def stream_kpi(request: Request):
        async def generator():
            while True:
                data = execute_sql(sql, params)
                yield f"data: {json.dumps(data)}\n\n"
                await asyncio.sleep(30)
        return StreamingResponse(generator(), media_type="text/event-stream")

For most dashboard use cases, Option A (60-second polling) with server-side
caching (15-minute TTL) is the right trade-off — users see data at most
15 minutes stale, warehouse only gets 1 query per 15 minutes regardless of
how many users are polling.
```

---

## PROMPT 7 — Full File Conversion (End-to-End)

Use this for a complete file-by-file migration.

```
I am migrating a complete feature from Supabase to FastAPI + Databricks DBSQL.

The feature is: [DESCRIBE THE FEATURE e.g. "Margin KPI dashboard section"]

Files to convert:
1. [PASTE supabase query file]
2. [PASTE React component that uses it]
3. [PASTE TypeScript types]

Produce:
1. backend/routes/[feature].py    — FastAPI endpoints with SQL queries
2. backend/models.py additions    — Pydantic request/response models
3. frontend/api/[feature].ts      — Typed fetch functions (no SQL, no Supabase)
4. frontend/api/use[Feature].ts   — React hooks with loading/error/data state
5. frontend/components/[Feature]  — Updated component using the new hooks

Rules:
- All SQL lives in the backend only
- Frontend only knows about request/response types
- Use QueryBuilder for simple queries, raw_sql() for JOINs/CTEs
- Run parallel queries with execute_sql_many() instead of Promise.all
- Add @cached(ttl_minutes=15) to read endpoints
- Never cache write endpoints (POST/PUT that modify data)
- Use named SQL parameters (:param) never string interpolation
- Read authenticated user from request.headers.get("X-Forwarded-User")

Reference the full boilerplate in databricks_template/ for patterns.
```
