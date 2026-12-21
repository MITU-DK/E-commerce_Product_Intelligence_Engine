import sqlite3
from time import perf_counter

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from services.infra import search_metrics
from services.search.discovery import Selection, translate
from services.search.search_service import SearchFailure, run_debug, run_search
from services.search.snapshot import active_snapshot

router = APIRouter()


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=512)
    variant: str | None = None
    selection: Selection | None = None
    top_k: int = Field(default=5, ge=1, le=20)


@router.get("/search/stats")
def stats():
    try:
        return search_metrics.report()
    except (sqlite3.Error, OSError) as exc:
        raise HTTPException(503, "Analytics storage is unavailable") from exc


@router.post("/search")
def search(request: SearchRequest):
    started = perf_counter()
    try:
        result = run_search(request, started)
    except Exception as exc:
        search_metrics.observe(None, False, (perf_counter() - started) * 1000, "failed")
        if isinstance(exc, SearchFailure):
            raise HTTPException(exc.status, exc.message) from exc
        raise
    search_metrics.observe(result["count"], result["cache_hit"], result["elapsed_ms"], result["ranking"])
    return result


class DebugRequest(SearchRequest):
    rerank: bool = False
    lambdamart: bool = False


@router.post("/search/debug")
def debug_search(request: DebugRequest):
    try:
        return run_debug(request)
    except SearchFailure as failure:
        raise HTTPException(failure.status, failure.message) from failure


@router.get("/suggest")
def suggest(q: str = Query(max_length=100)):
    try:
        return {"items": active_snapshot().suggestions.complete(translate(q))}
    except LookupError:
        return {"items": []}
