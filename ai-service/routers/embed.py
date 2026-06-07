from fastapi import APIRouter, HTTPException
from services.vector_service import process_and_upsert_embeddings

router = APIRouter()

@router.post("/embed")
def embed_catalog():
    try:
        result = process_and_upsert_embeddings()
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to embed catalog: {str(e)}")
