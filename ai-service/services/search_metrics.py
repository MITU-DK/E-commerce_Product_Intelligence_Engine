"""Catalog search telemetry. Store numeric events only, never query or product text."""
import json
import logging
import math
import os
import sqlite3
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from threading import Lock

from redis import Redis, RedisError

_lock = Lock()
_cache_errors = 0
_pruned = 0
PRUNE_SECONDS = 60
_DEFAULT_PATH = Path(__file__).resolve().parents[1] / ".local" / "metrics.sqlite3"


@lru_cache(maxsize=1)
def client():
    url = os.getenv("SEARCH_REDIS_URL")
    if url:
        return Redis.from_url(url, socket_timeout=.25, socket_connect_timeout=.25)


def _cache_error():
    global _cache_errors
    with _lock:
        _cache_errors += 1


def read(key):
    try:
        store = client()
        payload = store.get(key) if store else None
        if payload:
            return json.loads(payload)
    except (RedisError, ValueError):
        _cache_error()
    return None


def save(key, value):
    try:
        store = client()
        if store:
            store.setex(key, 300, json.dumps(value))
    except (RedisError, ValueError):
        _cache_error()


def connect():
    path = Path(os.getenv("SEARCH_METRICS_PATH", _DEFAULT_PATH))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=.3)
    try:
        # WAL lets readers and one writer overlap, and NORMAL avoids an fsync per search.
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("""CREATE TABLE IF NOT EXISTS searches (
            ts INTEGER NOT NULL, results INTEGER, hit INTEGER, elapsed REAL, method TEXT
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS search_time ON searches(ts)")
        return db
    except Exception:
        db.close()
        raise


def observe(count, hit, milliseconds, method="hybrid"):
    global _pruned
    now = int(time.time())
    try:
        with closing(connect()) as db, db:
            if now - _pruned >= PRUNE_SECONDS:
                _pruned = now
                db.execute("DELETE FROM searches WHERE ts < ?", (now - 86400,))
            db.execute("INSERT INTO searches VALUES (?, ?, ?, ?, ?)",
                       (now, count, hit, milliseconds, method))
    except (sqlite3.Error, OSError):
        logging.warning("Search metrics unavailable")


def report():
    now = int(time.time())
    start = now - 86400
    with closing(connect()) as db:
        searches, empty, hits, failures = db.execute("""
            SELECT count(results), coalesce(sum(results = 0),0), coalesce(sum(hit),0),
                   coalesce(sum(results IS NULL),0) FROM searches WHERE ts > ?
        """, (start,)).fetchone()
        recent = db.execute("""SELECT elapsed FROM searches WHERE ts > ? AND results IS NOT NULL
                                ORDER BY ts DESC, rowid DESC LIMIT 1000""", (start,)).fetchall()
        buckets = db.execute("""SELECT (ts - ? - 1) / 3600, count(results), sum(results=0),
                                  sum(results IS NULL) FROM searches WHERE ts > ? AND ts <= ?
                                  GROUP BY 1""", (start, start, now)).fetchall()
        by_method = db.execute("""SELECT method,count(*),round(avg(elapsed),2),sum(hit)
                                  FROM searches WHERE ts > ? AND results IS NOT NULL
                                  GROUP BY method ORDER BY method""", (start,)).fetchall()
    hourly = [dict(start=start + i*3600, searches=0, empty=0, failures=0) for i in range(24)]
    for hour, total, zero, failed in buckets:
        hourly[hour].update(searches=total, empty=zero or 0, failures=failed)
    ordered = sorted(ms for ms, in recent)

    def percentile(p):
        return round(ordered[math.ceil(p * len(ordered)) - 1], 2) if ordered else None

    return {"scope": "last_24_hours", "as_of": now, "searches": searches,
            "empty_results": empty, "cache_hits": hits, "failures": failures,
            "process_cache_errors": _cache_errors, "latency_samples": len(ordered),
            "p50_ms": percentile(.5), "p95_ms": percentile(.95), "hourly": hourly,
            "methods": [dict(name=m, searches=n, mean_ms=avg, hits=h) for m, n, avg, h in by_method]}
