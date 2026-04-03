"""
server.py
=========
FastAPI application entry point.
Equivalent to: Supabase Edge Functions + frontend supabase client combined.

Startup:
    Local:      uvicorn server:app --reload --port 8000
    Databricks: defined in app.yaml, started automatically
"""

import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routes.kpi import router as kpi_router
# from routes.targets import router as targets_router   # add when ready
# from routes.agents  import router as agents_router    # add when ready

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="AC360 Control Tower API")

# ---------------------------------------------------------------------------
# CORS — allow frontend dev server (localhost:5173) in development
# In production on Databricks Apps, frontend is served from same origin
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Audit middleware — logs every request with authenticated user identity
# Equivalent to Supabase's built-in request logging
# ---------------------------------------------------------------------------
@app.middleware("http")
async def audit_middleware(request: Request, call_next):
    user = request.headers.get("X-Forwarded-User", "local-dev")
    logger.info(f"[{request.method}] {request.url.path} — user: {user}")
    response = await call_next(request)
    logger.info(f"[{request.method}] {request.url.path} — status: {response.status_code}")
    return response

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
app.include_router(kpi_router)
# app.include_router(targets_router)
# app.include_router(agents_router)

@app.get("/api/health")
def health():
    return {"status": "ok"}

# ---------------------------------------------------------------------------
# Serve React frontend (production only — Vite dev server used in development)
# Must be mounted LAST so API routes take precedence
# ---------------------------------------------------------------------------
dist_path = Path(__file__).parent / "dist"
if dist_path.exists():
    app.mount("/", StaticFiles(directory=str(dist_path), html=True), name="static")
    logger.info(f"Serving frontend from {dist_path}")
else:
    logger.info("No dist/ directory found — running in API-only mode")
