from fastapi import APIRouter, HTTPException

router = APIRouter()

@router.get("/health")
def health_check():
    return {"status": "healthy"}


@router.get("/ready")
def ready():
    """Healthy and able to answer searches: the vector database is reachable and a catalog is published."""
    from services.catalog import qdrant_store as store
    try:
        published = store.current(store.database())
    except Exception as exc:
        raise HTTPException(503, "Vector database unavailable.") from exc
    if not published:
        raise HTTPException(503, "No catalog is published yet.")
    return {"status": "ready", "collection": published}
