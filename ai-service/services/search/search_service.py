"""Search orchestration: parse, refine, retrieve with a cache, explain. Free of web-framework types."""
import os
from time import perf_counter

from services.search import learned
from services.infra import search_metrics
from services.search.decisions import from_filters
from services.search.discovery import refine, translate
from services.infra.llm_service import generate_bulk_explanations, parse_query_with_llm
from services.catalog.qdrant_store import reranker
from services.search.query_plan import interpret
from services.search.ranking import digest
from services.search.ranking_policy import RankingPolicy
from services.search.search_trace import SearchTrace
from services.search.snapshot import DenseUnavailable, active_snapshot

DEFAULT_BUDGET_MS = 350
CACHED_METHODS = ("hybrid", "reranked", "learned")


class SearchFailure(Exception):
    """A request-level failure with the HTTP status the API should report."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _clean(query):
    query = query.strip()
    if not query:
        raise SearchFailure(400, "Query cannot be empty")
    return query


def _active_index():
    try:
        return active_snapshot()
    except LookupError as exc:
        raise SearchFailure(409, str(exc)) from exc
    except Exception as exc:
        raise SearchFailure(503, "Cannot verify the active catalog. Retry shortly.") from exc


def _plan(query, hints=None):
    try:
        return interpret(translate(query), hints)
    except ValueError as exc:
        raise SearchFailure(422, str(exc)) from exc


def _rerank_mode(variant):
    mode = os.getenv("SEARCH_RERANK", "0")
    if variant in ("adaptive", "hybrid"):
        mode = "auto" if variant == "adaptive" else "0"
    return mode if mode in {"auto", "1", "learned"} else "0"


def _budget_ms():
    try:
        return max(0, int(os.getenv("RERANK_BUDGET_MS", str(DEFAULT_BUDGET_MS))))
    except ValueError:
        return DEFAULT_BUDGET_MS


def _is_valid_entry(cached):
    return (isinstance(cached, dict) and isinstance(cached.get("results"), list)
            and all(isinstance(row, dict) and "product_id" in row for row in cached["results"])
            and cached.get("ranking") in CACHED_METHODS and isinstance(cached.get("reason"), str))


def _retrieve(index, query, plan, filters, top_k, mode, budget, started):
    """Return (entry, cache_hit). Degraded or budget-limited answers are never cached."""
    key = "search:v5:" + digest([index.name, query, filters, top_k, mode, budget, learned.artifact()])
    cached = search_metrics.read(key)
    if _is_valid_entry(cached):
        return cached, True
    policy = RankingPolicy(mode, started, budget, reranker)
    try:
        results = index.retrieve(plan["retrieval_query"], filters, top_k, policy=policy)
    except DenseUnavailable:
        fallback = RankingPolicy("0", started, budget, reranker)
        results = index.retrieve(plan["retrieval_query"], filters, top_k, strategy="keyword", policy=fallback)
        policy.method, policy.reason, policy.degraded = "keyword", "vectors_unavailable", True
    entry = {"results": results, "ranking": policy.method, "reason": policy.reason}
    if not policy.degraded and policy.reason != "budget_spent":
        search_metrics.save(key, entry)
    return entry, False


def _empty_refinement(query, plan, index, filters, facets, started):
    # A conflicting facet can overwrite a mandatory query filter. Never carry that into a decision.
    compatible = all(filters.get(k) == v for k, v in plan["filters"].items()
                     if k in ("category", "brand", "ram", "storage"))
    return {"query": query, **plan, "scenario": from_filters(filters) if compatible else None,
            "facets": facets, "eligible": 0, "results": [], "count": 0,
            "ranking": "filtered", "ranking_reason": "no_candidates", "version": index.name,
            "cache_hit": False, "elapsed_ms": round((perf_counter() - started) * 1000, 2)}


def _attach_explanations(query, results):
    explanations = generate_bulk_explanations(query, results) if results else {}
    for product in results:
        explanation = explanations.get(product["product_id"])
        product["ai_explanation"] = explanation if isinstance(explanation, str) else ""


def run_search(request, started):
    query = _clean(request.query)
    index = _active_index()
    plan = _plan(query, parse_query_with_llm(query))
    filters, facets, total = plan["filters"], {}, None
    if request.selection is not None:
        filters, facets, total = refine(index, filters, request.selection)
        if not total:
            return _empty_refinement(query, plan, index, filters, facets, started)
        plan["filters"] = filters
    entry, hit = _retrieve(index, query, plan, filters, request.top_k,
                           _rerank_mode(request.variant), _budget_ms(), started)
    results = entry["results"]
    _attach_explanations(query, results)
    return {"query": query, **plan, "scenario": from_filters(filters), "facets": facets, "eligible": total,
            "results": results, "count": len(results), "ranking": entry["ranking"],
            "ranking_reason": entry["reason"], "version": index.name, "cache_hit": hit,
            "elapsed_ms": round((perf_counter() - started) * 1000, 2)}


def run_debug(request):
    """Run uncached with deterministic parsing and no customer analytics."""
    query = _clean(request.query)
    trace = SearchTrace()
    plan = _plan(query)
    filters = plan["filters"]
    trace.mark("Parsing")
    try:
        index = active_snapshot()
        trace.mark("Catalog lookup")
        model = reranker() if request.rerank and not request.lambdamart else None
        if model is not None:
            trace.mark("Model lookup")
        index.retrieve(plan["retrieval_query"], filters, request.top_k, cross_encoder=model, trace=trace)
        if request.lambdamart and trace.ranks["hybrid"]:
            pool = [row["id"] for row in trace.ranks["hybrid"]]
            ids, values = learned.rank(plan["retrieval_query"], pool, index.products)
            trace.mark("LambdaMART")
            trace.record("reranked", ids, values, index.products)
    except LookupError as exc:
        raise SearchFailure(409, str(exc)) from exc
    except Exception as exc:
        raise SearchFailure(503, "Check the catalog connection and local search models.") from exc
    return {"query": query, **plan, "version": index.name, "size": len(index.products),
            "eligible": trace.eligible, "rejections": trace.rejections, "top_k": request.top_k,
            "rerank": request.rerank or request.lambdamart, "lambdamart": request.lambdamart,
            "ranks": trace.ranks, "products": trace.products, "timings": trace.timings,
            "elapsed_ms": round((perf_counter() - trace.started) * 1000, 3)}
