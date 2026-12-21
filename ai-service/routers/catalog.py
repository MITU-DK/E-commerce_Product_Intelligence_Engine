from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from services.search.cards import card
from services.search.snapshot import active_snapshot

router = APIRouter()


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


class ProductIds(BaseModel):
    ids: list[str] = Field(max_length=100)


@router.post("/products")
def products_by_id(request: ProductIds):
    index = active_snapshot()
    return {"version": index.name, "results": [card(index,index.products[i]) for i in request.ids if i in index.products]}


@router.get("/reviews")
def review_summary(product: str, version: str):
    from services.search.reviews import summarize
    index = active_snapshot()
    if index.name != version or product not in index.products:
        raise HTTPException(409, "Refresh the catalog to read reviews.")
    return {"aspects": summarize(index.products[product]["specs"].get("reviews"))}


@router.post("/visual")
def visual(file: UploadFile):
    from services.search import vision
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
