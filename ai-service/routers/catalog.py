from fastapi import APIRouter, HTTPException, Query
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
