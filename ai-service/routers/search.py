import os
import sqlite3
from time import perf_counter

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from services import search_metrics
from services.ranking_policy import RankingPolicy
from services.search_trace import SearchTrace
from services.llm_service import generate_bulk_explanations, parse_query_with_llm
from services.ranking import digest
from services.query_plan import interpret
from services.vector_service import DenseUnavailable, active_snapshot, reranker

router = APIRouter()


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=512)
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
    except Exception:
        search_metrics.observe(None, False, (perf_counter()-started)*1000, "failed")
        raise
    search_metrics.observe(result["count"], result["cache_hit"], result["elapsed_ms"], result["ranking"])
    return result


def run_search(request, started):
    query = request.query.strip()
    if not query:
        raise HTTPException(400, "Query cannot be empty")
    try:
        index = active_snapshot()
    except LookupError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Cannot verify the active catalog. Retry shortly.") from exc
    try:
        plan = interpret(query, parse_query_with_llm(query))
        filters = plan["filters"]
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    mode = os.getenv("SEARCH_RERANK", "0")
    if mode not in {"auto", "1"}:
        mode = "0"
    try:
        budget = max(0, int(os.getenv("RERANK_BUDGET_MS", "350")))
    except ValueError:
        budget = 350
    key = "search:v5:" + digest([index.name, query, filters, request.top_k, mode, budget])
    cached = search_metrics.read(key)
    hit = (isinstance(cached, dict) and isinstance(cached.get("results"), list)
           and all(isinstance(row, dict) and "product_id" in row for row in cached["results"])
           and cached.get("ranking") in ("hybrid", "reranked") and isinstance(cached.get("reason"), str))
    if not hit:
        policy = RankingPolicy(mode, started, budget, reranker)
        try:
            results = index.retrieve(plan["retrieval_query"], filters, request.top_k, policy=policy)
        except DenseUnavailable:
            fallback = RankingPolicy("0", started, budget, reranker)
            results = index.retrieve(plan["retrieval_query"], filters, request.top_k,
                                     strategy="keyword", policy=fallback)
            policy.method = "keyword"
            policy.reason = "vectors_unavailable"
            policy.degraded = True
        cached = {"results": results, "ranking": policy.method, "reason": policy.reason}
        if not policy.degraded and policy.reason != "budget_spent":
            search_metrics.save(key, cached)
    results = cached["results"]
    explanations = generate_bulk_explanations(query, results) if results else {}
    for product in results:
        explanation = explanations.get(product["product_id"])
        product["ai_explanation"] = explanation if isinstance(explanation, str) else ""
    elapsed = round((perf_counter() - started) * 1000, 2)
    return {"query": query, **plan, "results": results, "count": len(results),
            "ranking": cached["ranking"], "ranking_reason": cached["reason"], "version": index.name,
            "cache_hit": hit, "elapsed_ms": elapsed}


class DebugRequest(SearchRequest):
    rerank: bool = False


@router.post("/search/debug")
def debug_search(request: DebugRequest):
    """Run uncached with deterministic parsing and no customer analytics."""
    query = request.query.strip()
    if not query:
        raise HTTPException(400, "Query cannot be empty")
    trace = SearchTrace()
    try:
        plan = interpret(query)
        filters = plan["filters"]
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    trace.mark("Parsing")
    try:
        index = active_snapshot()
        trace.mark("Catalog lookup")
        model = reranker() if request.rerank else None
        if request.rerank:
            trace.mark("Model lookup")
        index.retrieve(plan["retrieval_query"], filters, request.top_k, cross_encoder=model, trace=trace)
    except LookupError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Check the catalog connection and local search models.") from exc
    return {"query": query, **plan, "version": index.name,
            "size": len(index.products), "eligible": trace.eligible, "rejections": trace.rejections,
            "top_k": request.top_k, "rerank": request.rerank, "ranks": trace.ranks,
            "products": trace.products, "timings": trace.timings,
            "elapsed_ms": round((perf_counter() - trace.started) * 1000, 3)}


@router.get("/catalog/overview")
def overview(category: str = "", offset: int = Query(default=0, ge=0)):
    try:
        index = active_snapshot()
    except LookupError:
        return {"count": 0, "categories": []}
    except Exception as exc:
        raise HTTPException(503, "Catalog unavailable.") from exc
    rows = index.categories.get(category, []) if category else index.browse
    names = sorted(index.categories, key=lambda key: (-len(index.categories[key]), key))
    return {
        "count": len(index.browse), "version": index.name, "demo": index.demo,
        "preview": rows[offset:offset + 12], "total": len(rows),
        "categories": [{"name": key, "count": len(index.categories[key])} for key in names[:6]],
    }
