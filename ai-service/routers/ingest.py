from fastapi import APIRouter, UploadFile, File, HTTPException
from services.parser_service import parse_and_save_catalog

router = APIRouter()

@router.post("/ingest")
async def ingest_catalog(file: UploadFile = File(...)):
    if not file.filename.endswith(('.csv', '.json')):
        raise HTTPException(status_code=400, detail="Only .csv and .json files are supported")
    
    contents = await file.read()
    
    try:
        result = parse_and_save_catalog(file.filename, contents)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {str(e)}")
