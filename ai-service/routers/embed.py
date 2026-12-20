import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.catalog_store import CatalogConflict
from services.vector_service import process_and_upsert_embeddings

router = APIRouter()


class IndexRequest(BaseModel):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/embed")
def embed_catalog(request: IndexRequest | None = None):
    # Bodyless calls retain the CLI's explicit "index current catalog" behavior.
    try:
        return process_and_upsert_embeddings(request.revision if request else None)
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logging.exception("Catalog indexing failed")
        raise HTTPException(503, "Indexing failed. Check the model and vector database.") from exc


class Publication(IndexRequest):
    rollback: bool = False


def queue():
    from services.catalog_store import postgres_catalog
    store = postgres_catalog()
    if not store:
        raise HTTPException(503, "Publication jobs require PostgreSQL.")
    return store


@router.post("/jobs", status_code=202)
def submit(request: Publication):
    try:
        return {"id": queue().submit(request.revision, request.rollback)}
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/jobs")
def jobs(job_id: int | None = None):
    return {"jobs": queue().jobs(job_id)}
