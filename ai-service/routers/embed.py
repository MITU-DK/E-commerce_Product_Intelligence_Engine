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
