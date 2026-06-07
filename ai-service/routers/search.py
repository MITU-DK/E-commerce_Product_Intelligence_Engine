from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.vector_service import search_products   #defined in vector_service.py
from services.llm_service import parse_query_with_llm

router = APIRouter()

# Request body schema: the user's natural language query + how many results to return
class SearchRequest(BaseModel):
    query: str
    top_k: int = 5  # default to top 5 results

@router.post("/search")
def search(request: SearchRequest):
    """
    Phase 6 - Hybrid Search Pipeline.
    1. Parse natural language query to extract structured filters (using Groq LLM).
    2. Embed the query and run hybrid similarity search against Qdrant, applying filters.
    3. Return the top_k most relevant products and the extracted filters.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    try:
        # Step 1: Extract filters using LLM
        filters = parse_query_with_llm(request.query)

        # Step 2: Hybrid search in Qdrant
        results = search_products(query=request.query, filters=filters, top_k=request.top_k)

        # Step 3: Return results and filters
        return {
            "query": request.query,
            "filters": filters,
            "results": results,
            "count": len(results),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
