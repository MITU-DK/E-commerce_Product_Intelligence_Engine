from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.catalog.postgres_catalog import CatalogConflict, postgres_catalog

router = APIRouter()


class Publication(BaseModel):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    rollback: bool = False


def queue():
    try:
        return postgres_catalog()
    except CatalogConflict as exc:
        raise HTTPException(503, "Publication jobs require PostgreSQL.") from exc


@router.post("/jobs", status_code=202)
def submit(request: Publication):
    try:
        return {"id": queue().submit(request.revision, request.rollback)}
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/jobs")
def jobs(job_id: int | None = None):
    return {"jobs": queue().jobs(job_id)}
