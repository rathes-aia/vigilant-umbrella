"""
cache.py
========
In-memory TTL cache for SQL query results.

Why: Dashboard KPI data is refreshed by batch pipelines, not in real-time.
     Caching for 5-15 minutes means 50 concurrent users = 1 warehouse query
     instead of 50.

Usage:
    from cache import cached

    @cached(ttl_minutes=15)
    def get_margin_kpi(hierarchy: str, year: int, months_key: str) -> dict:
        ...  # expensive SQL query here

Note:
    - Cache is in-process memory — lost on app restart/redeploy
    - Cache key is built from function arguments automatically
    - For write endpoints (target submit), do NOT use this cache
"""

import hashlib
import json
import logging
from datetime import datetime, timedelta
from functools import wraps
from typing import Any, Callable

logger = logging.getLogger(__name__)

_store: dict[str, tuple[Any, datetime]] = {}


def _make_key(fn_name: str, args: tuple, kwargs: dict) -> str:
    """Build a deterministic cache key from function name + arguments."""
    payload = {"fn": fn_name, "args": args, "kwargs": kwargs}
    return hashlib.md5(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def get_cached(key: str, ttl_minutes: int, fetch_fn: Callable) -> Any:
    """
    Low-level cache getter.
    Returns cached value if fresh, otherwise calls fetch_fn() and caches result.
    """
    now = datetime.utcnow()
    if key in _store:
        value, expires_at = _store[key]
        if now < expires_at:
            logger.debug(f"Cache HIT: {key[:12]}...")
            return value

    logger.debug(f"Cache MISS: {key[:12]}... fetching from warehouse")
    result = fetch_fn()
    _store[key] = (result, now + timedelta(minutes=ttl_minutes))
    return result


def cached(ttl_minutes: int = 15):
    """
    Decorator for caching function results.

    Example:
        @cached(ttl_minutes=15)
        def fetch_vonb_actual(hierarchy: str, year: int) -> list[dict]:
            sql, params = QueryBuilder('kyp_actual').select('SUM(vonb) AS vonb')...build()
            return execute_sql(sql, params)
    """
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            key = _make_key(fn.__name__, args, kwargs)
            return get_cached(key, ttl_minutes, lambda: fn(*args, **kwargs))
        return wrapper
    return decorator


def invalidate(prefix: str | None = None) -> int:
    """
    Manually invalidate cache entries.
    Call this after a write operation (e.g. target submit) to force fresh reads.

    Args:
        prefix: If provided, only invalidate keys containing this string.
                If None, clears the entire cache.

    Returns:
        Number of entries invalidated.
    """
    global _store
    if prefix is None:
        count = len(_store)
        _store = {}
        logger.info(f"Cache fully cleared ({count} entries)")
        return count

    to_delete = [k for k in _store if prefix in k]
    for k in to_delete:
        del _store[k]
    logger.info(f"Cache invalidated {len(to_delete)} entries matching '{prefix}'")
    return len(to_delete)
