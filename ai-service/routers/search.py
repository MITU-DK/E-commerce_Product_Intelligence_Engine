from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.vector_service import search_products   #defined in vector_service.py

router = APIRouter()

# Request body schema: the user's natural language query + how many results to return
class SearchRequest(BaseModel):
    query: str
    top_k: int = 5  # default to top 5 results

@router.post("/search")
def search(request: SearchRequest):
    """
    Phase 4 - Search Pipeline.
    Accepts a natural language query, embeds it, and runs a
    cosine similarity search against the Qdrant products collection.
    Returns the top_k most relevant products with their similarity scores.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    try:
        results = search_products(query=request.query, top_k=request.top_k)
        return {
            "query": request.query,
            "results": results,
            "count": len(results),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
