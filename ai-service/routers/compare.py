from fastapi import APIRouter
from pydantic import BaseModel, Field

from services.infra.llm_service import generate_comparison_summary

router = APIRouter()


class ProductInput(BaseModel):
    name: str = Field(min_length=1)
    price: float = Field(ge=0, allow_inf_nan=False)
    rating: float | None = Field(None, ge=0, le=5)
    description: str = ""
    specs: dict = Field(default_factory=dict)


class CompareRequest(BaseModel):
    products: list[ProductInput] = Field(min_length=2, max_length=3)


@router.post("/compare")
def compare_products(request: CompareRequest):
    return {"summary": generate_comparison_summary([p.model_dump() for p in request.products])}
