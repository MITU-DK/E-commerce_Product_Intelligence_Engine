from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.search.query_plan import constraints
from services.search.recommendations import recommend
from services.search.snapshot import active_snapshot

router = APIRouter()


class Alternatives(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=256)
    query: str = Field(min_length=1, max_length=512)
    hints: dict[str, str] = Field(default_factory=dict, max_length=4)
    preference: Literal["similarity", "price", "rating", "brand"] = "similarity"
    cheaper: bool = False
    limit: int = Field(default=3, ge=1, le=8)


@router.post("/recommendations")
def alternatives(request: Alternatives):
    try:
        filters = constraints(request.query, request.hints)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        index = active_snapshot()
        if request.version != index.name:
            raise HTTPException(409, "The catalog changed. Run your search again.")
        if request.product_id not in index.products:
            raise HTTPException(404, "Product not found.")
        results = recommend(index, request.product_id, filters, request.cheaper, request.limit, request.preference)
        return {"version": index.name, "results": results}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Alternatives are temporarily unavailable.") from exc
