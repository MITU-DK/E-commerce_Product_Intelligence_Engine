from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List
from services.llm_service import generate_comparison_summary

router = APIRouter()


class ProductInput(BaseModel):
    name: str
    price: float
    rating: float = 4.0
    description: str = ""
    specs: dict = {}


class CompareRequest(BaseModel):
    products: List[ProductInput]


@router.post("/compare")
def compare_products(request: CompareRequest):
    """
    Phase 9 - AI Product Comparison.
    Accepts a list of 2-3 products from the frontend compare tray,
    sends them to the Groq LLM, and returns a structured AI verdict.
    """
    if len(request.products) < 2:
        raise HTTPException(status_code=400, detail="Please provide at least 2 products to compare.")

    if len(request.products) > 3:
        raise HTTPException(status_code=400, detail="You can compare at most 3 products at a time.")

    try:
        # Convert Pydantic models to plain dicts for the LLM service
        products_as_dicts = [p.model_dump() for p in request.products]
        summary = generate_comparison_summary(products_as_dicts)
        return {"summary": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
