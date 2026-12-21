import sqlite3
from time import perf_counter

from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from services import search_metrics
from services.decisions import Scenario, decide
from services.discovery import Selection, translate
from services.search_service import SearchFailure, run_debug, run_search
from services.snapshot import active_snapshot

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
