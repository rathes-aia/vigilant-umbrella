# Supabase → FastAPI + Databricks DBSQL Boilerplate

## Official Databricks References

These are the authoritative repos and docs this boilerplate is based on:

| Resource | What it covers |
|---|---|
| [databricks/app-templates](https://github.com/databricks/app-templates) | Official Databricks App templates (AppKit, React, Node.js) |
| [Paldom/databricks-apps-fastapi-starter](https://github.com/Paldom/databricks-apps-fastapi-starter) | FastAPI + Delta tables + Vector Search + Genie + Jobs in one app |
| [databricks-solutions/claude-databricks-app-template](https://github.com/databricks-solutions/claude-databricks-app-template) | Claude AI + Databricks App template |
| [databricks/databricks-sql-python](https://github.com/databricks/databricks-sql-python) | Official DBSQL Connector (Thrift-based, DB-API 2.0) |
| [databricks/databricks-sdk-py](https://github.com/databricks/databricks-sdk-py) | Official Python SDK (WorkspaceClient, Statement Execution) |
| [apps-cookbook.dev](https://apps-cookbook.dev/docs/category/fastapi/) | Official Databricks Apps Cookbook — FastAPI patterns |
| [sjrusso8/fastapi-lakehouse](https://github.com/sjrusso8/fastapi-lakehouse) | FastAPI + Databricks Lakehouse community example |

---

## Directory Structure

```
databricks_template/
├── backend/
│   ├── databricks_client.py        # Strategy 1: SDK Statement Execution (analytical reads)
│   ├── databricks_sql_connector.py # Strategy 2: DBSQL Connector / cursor-style access
│   ├── query_builder.py            # Fluent SQL builder — mirrors Supabase .from().select().eq()
│   ├── models.py                   # Pydantic request/response models
│   ├── cache.py                    # In-memory TTL cache
│   ├── server.py                   # FastAPI entry point
│   └── routes/
│       └── kpi.py                  # KPI endpoints — replaces fetchMarginKpiData() etc.
│
├── frontend/
│   └── api/
│       ├── client.ts               # Typed fetch wrapper (replaces Supabase JS client)
│       ├── kpi.ts                  # Typed fetch functions (replaces query_mapping)
│       └── useKpi.ts               # React hooks with loading/error/data state
│
├── CONVERSION_PROMPTS.md           # AI prompts for converting each file type
└── README.md
```

---

## Which Connection Strategy to Use

Choose based on what the endpoint does:

```
Is it a READ of a large Delta table (analytics, aggregations)?
    └── YES → databricks_client.py   (SDK Statement Execution)
              Good for: KPI tiles, monthly trend, district table
              Queries: SELECT SUM(...) GROUP BY, window functions, JOINs on Delta

Is it a frequent small READ with cursor-style access?
    └── YES → databricks_sql_connector.py  (DBSQL Connector)
              Good for: lookups, fetchone(), streaming large results as Arrow
              Queries: SELECT with fetchmany(), fetchone(), fetchall_arrow()

Is it a WRITE or CRUD operation (user submits data)?
    └── YES → Write back to Delta via execute_sql() with INSERT/UPDATE
              Good for: Target Setting submissions, approvals
              Queries: INSERT INTO ..., UPDATE ... SET ...
```

---

## Key Architectural Difference from Supabase

```
SUPABASE — frontend builds and executes queries directly:

  Browser
    │  supabase.from('kyp_actual').select('vonb').eq('hierarchy', h).in('month', months)
    ▼
  Supabase API (PostgREST)
    ▼
  PostgreSQL

FASTAPI + DATABRICKS — frontend sends filters, backend owns all SQL:

  Browser
    │  POST /api/kpi/margin  { hierarchy, year, months, period }
    ▼
  FastAPI (server.py)
    │  QueryBuilder('kyp_actual').select('SUM(vonb)').eq('hierarchy', h).in_('month', months).build()
    ▼
  Databricks SQL Warehouse
    ▼
  Delta Lake / Unity Catalog
```

---

## Conversion Mapping: Supabase → FastAPI + Databricks

### Connection

| Supabase | FastAPI + Databricks |
|---|---|
| `createClient(url, anonKey)` | `WorkspaceClient()` — no args, auto-auth |
| `SUPABASE_URL` env var | `DATABRICKS_HOST` (auto-resolved) |
| `SUPABASE_ANON_KEY` env var | Token injected by Databricks Apps platform |
| Supabase auth session | `X-Forwarded-User` header (injected by proxy) |

### Query Builder

| Supabase | FastAPI + Databricks (QueryBuilder) |
|---|---|
| `.from('table')` | `QueryBuilder('table', catalog='...', schema='...')` |
| `.select('col1, col2')` | `.select('col1', 'SUM(col2) AS col2')` |
| `.eq('col', val)` | `.eq('col', val)` |
| `.neq('col', val)` | `.neq('col', val)` |
| `.in('col', [v1, v2])` | `.in_('col', [v1, v2])` |
| `.gte('col', val)` | `.gte('col', val)` |
| `.lte('col', val)` | `.lte('col', val)` |
| `.is('col', null)` | `.is_null('col')` |
| `.order('col', { ascending: false })` | `.order('col', descending=True)` |
| `.limit(n)` | `.limit(n)` |
| `.single()` | `rows[0] if rows else None` |

### Async / Parallel Queries

| Supabase | FastAPI + Databricks |
|---|---|
| `Promise.all([q1, q2, q3])` | `await execute_sql_many([(s1,p1),(s2,p2),(s3,p3)])` |
| `throwIfAnyQueryFailed(results)` | `except Exception as e: raise HTTPException(500, str(e))` |
| `result.data` | `rows` returned from `execute_sql()` |
| `result.error` | `RuntimeError` raised by `execute_sql()` |

### Auth

| Supabase | FastAPI + Databricks |
|---|---|
| `supabase.auth.getUser()` | `request.headers.get("X-Forwarded-User")` |
| `supabase.auth.signIn()` | Handled by Databricks Apps SSO — no code needed |
| `supabase.auth.signOut()` | Handled by platform |
| Row-level security (RLS) | Unity Catalog column/row-level permissions |

### Real-time

| Supabase | FastAPI + Databricks |
|---|---|
| `.subscribe()` channel | `setInterval(() => fetchData(), 60_000)` polling |
| Real-time broadcast | Server-Sent Events (SSE) via `StreamingResponse` |
| Presence | Not natively supported — use Redis or polling |

---

## How to Use the Conversion Prompts

1. Open `CONVERSION_PROMPTS.md`
2. Choose the prompt that matches what you're converting
3. Paste the relevant Supabase source code into the `[PASTE ... HERE]` section
4. Give it to Claude along with the boilerplate files as context
5. Start with **PROMPT 2** — it covers the most common case (query function → FastAPI endpoint)

---

## Key Recommendations from Official Databricks Repos

From [Paldom/databricks-apps-fastapi-starter](https://github.com/Paldom/databricks-apps-fastapi-starter):
- Use **Pydantic Settings** (`pydantic-settings`) for all configuration — not bare `os.environ.get()`
- Structure routes by feature: `routes/kpi.py`, `routes/targets.py`, `routes/agents.py`
- Use a single `WorkspaceClient()` instance per service capability

From [databricks/databricks-sql-python](https://github.com/databricks/databricks-sql-python):
- Use **named parameters** (`:param_name`) — never string interpolation
- Use `cursor.fetchall_arrow()` for large result sets (more efficient than Python dicts)
- The connector supports both `%(param)s` and `:param` named parameter styles

From [apps-cookbook.dev](https://apps-cookbook.dev/docs/category/fastapi/):
- Add a `/api/health` endpoint that also checks warehouse connectivity
- Use **FastAPI lifespan** context manager for startup/shutdown hooks
