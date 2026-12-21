import os
import sqlite3
from time import perf_counter

from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from services import search_metrics, learned
from services.decisions import Scenario, decide, from_filters
from services.discovery import Selection, refine, translate
from services.ranking_policy import RankingPolicy
from services.search_trace import SearchTrace
from services.llm_service import generate_bulk_explanations, parse_query_with_llm
from services.ranking import digest
from services.query_plan import interpret
from services.qdrant_store import reranker
from services.snapshot import DenseUnavailable, active_snapshot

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
        plan = interpret(translate(query), parse_query_with_llm(query))
        filters = plan["filters"]
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    facets = {}
    total = None
    if request.selection is not None:
        filters, facets, total = refine(index, filters, request.selection)
        if not total:
            # A conflicting facet can overwrite a mandatory query filter. Never carry that into a decision.
            compatible = all(filters.get(k) == v for k, v in plan["filters"].items()
                             if k in ("category", "brand", "ram", "storage"))
            return {"query":query, **plan, "scenario": from_filters(filters) if compatible else None,
                    "facets":facets, "eligible":0, "results":[], "count":0,
                    "ranking":"filtered", "ranking_reason":"no_candidates", "version":index.name,
                    "cache_hit":False, "elapsed_ms":round((perf_counter()-started)*1000,2)}
        plan["filters"] = filters
    mode = os.getenv("SEARCH_RERANK", "0")
    if request.variant in ("adaptive", "hybrid"):
        mode = "auto" if request.variant == "adaptive" else "0"
    if mode not in {"auto", "1", "learned"}:
        mode = "0"
    try:
        budget = max(0, int(os.getenv("RERANK_BUDGET_MS", "350")))
    except ValueError:
        budget = 350
    key = "search:v5:" + digest([index.name, query, filters, request.top_k, mode, budget, learned.artifact()])
    cached = search_metrics.read(key)
    hit = (isinstance(cached, dict) and isinstance(cached.get("results"), list)
           and all(isinstance(row, dict) and "product_id" in row for row in cached["results"])
           and cached.get("ranking") in ("hybrid", "reranked", "learned") and isinstance(cached.get("reason"), str))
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
    return {"query": query, **plan, "scenario":from_filters(filters), "facets": facets, "eligible": total, "results": results, "count": len(results),
            "ranking": cached["ranking"], "ranking_reason": cached["reason"], "version": index.name,
            "cache_hit": hit, "elapsed_ms": elapsed}


class DebugRequest(SearchRequest):
    rerank: bool = False
    lambdamart: bool = False


@router.post("/search/debug")
def debug_search(request: DebugRequest):
    """Run uncached with deterministic parsing and no customer analytics."""
    query = request.query.strip()
    if not query:
        raise HTTPException(400, "Query cannot be empty")
    trace = SearchTrace()
    try:
        plan = interpret(translate(query))
        filters = plan["filters"]
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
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
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Check the catalog connection and local search models.") from exc
    return {"query": query, **plan, "version": index.name,
            "size": len(index.products), "eligible": trace.eligible, "rejections": trace.rejections,
            "top_k": request.top_k, "rerank": request.rerank or request.lambdamart, "lambdamart": request.lambdamart, "ranks": trace.ranks,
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
        "archive": any(r["specs"].get("source") in ("Flipkart", "Smartprix") for r in rows[offset:offset + 12]),
        "preview": [card(index, row) for row in rows[offset:offset + 12]], "total": len(rows),
        "categories": [{"name": key, "count": len(index.categories[key])} for key in names[:6]],
    }


@router.get("/suggest")
def suggest(q: str = Query(max_length=100)):
    try:
        return {"items": active_snapshot().suggestions.complete(translate(q))}
    except LookupError:
        return {"items": []}


def card(index, row):
    pid = row["product_id"]
    return dict(row, offers=index.entities.offers(pid, index.products, index.all_ids),
                offer_basis=index.entities.evidence.get(pid))


class ProductIds(BaseModel):
    ids: list[str] = Field(max_length=100)


@router.post("/products")
def products_by_id(request: ProductIds):
    index = active_snapshot()
    return {"version": index.name, "results": [card(index,index.products[i]) for i in request.ids if i in index.products]}

@router.get("/reviews")
def review_summary(product: str, version: str):
    from services.reviews import summarize
    index = active_snapshot()
    if index.name != version or product not in index.products:
        raise HTTPException(409, "Refresh the catalog to read reviews.")
    return {"aspects": summarize(index.products[product]["specs"].get("reviews"))}


@router.post("/visual")
def visual(file: UploadFile):
    from services import vision
    if not vision.gate.acquire(blocking=False):
        raise HTTPException(429, "Visual search is busy. Retry shortly.")
    try:
        raw = file.file.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise HTTPException(413, "Use an image up to 5 MB.")
        try:
            image = vision.decode(raw)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        index = active_snapshot()
        ids, category = vision.lookup(image, index)
        if not ids:
            return {"category": category, "fallback": True}
        return {"category": category, "version": index.name, "results": [card(index,index.products[i]) for i in ids]}
    finally:
        vision.gate.release()


@router.post("/decisions")
def decisions(request: Scenario):
    try:
        index = active_snapshot()
    except LookupError as exc:
        raise HTTPException(409,"Index the catalog first.") from exc
    except Exception as exc:
        raise HTTPException(503, "Cannot verify the active catalog. Retry shortly.") from exc
    if request.version and request.version != index.name:
        raise HTTPException(409,"Catalog changed. Reload the decision to use current prices.")
    result = decide(index, request)
    for option in result["options"]:
        option["product"] = card(index, option["product"])
    return result
