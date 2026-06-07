from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.llm_service import parse_query_with_llm

router = APIRouter(prefix="/query", tags=["Query Understanding"])

# Request body: just the raw user query string
class ParseRequest(BaseModel):
    query: str

@router.post("/parse")
def parse_query(request: ParseRequest):
    """
    Sends the user's raw natural language query to the Groq LLM
    and returns a structured filter object (category, brand, price range, etc.)
    consumed by the search pipeline for Hybrid Search.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    try:
        filters = parse_query_with_llm(request.query)
        return {
            "query": request.query,
            "filters": filters,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query parsing failed: {str(e)}")
