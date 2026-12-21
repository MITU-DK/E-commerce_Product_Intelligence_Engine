import logging

from psycopg import Error as DatabaseError

from fastapi import APIRouter, HTTPException, UploadFile

from services.catalog.postgres_catalog import CatalogConflict
from services.catalog.parser_service import parse_and_save_catalog

router = APIRouter()
MAX_BYTES = 50 * 1024 * 1024


@router.post("/ingest")
def ingest_catalog(file: UploadFile):
    if not file.filename or not file.filename.lower().endswith((".csv", ".json")):
        raise HTTPException(400, "Only CSV and JSON files are supported.")
    if file.size is not None and file.size > MAX_BYTES:
        raise HTTPException(413, "Catalog exceeds the 50 MB limit.")
    contents = file.file.read(MAX_BYTES + 1)
    if len(contents) > MAX_BYTES:
        raise HTTPException(413, "Catalog exceeds the 50 MB limit.")
    try:
        return parse_and_save_catalog(file.filename, contents)
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except (ValueError, OverflowError, RecursionError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, DatabaseError) as exc:
        logging.exception("Could not stage catalog")
        raise HTTPException(503, "Catalog storage is unavailable.") from exc
