from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.llm_service import parse_query_with_llm
from services.query_plan import interpret

router = APIRouter(prefix="/query", tags=["Query Understanding"])


class ParseRequest(BaseModel):
    query: str = Field(min_length=1, max_length=512)


@router.post("/parse")
def parse_query(request: ParseRequest):
    query = request.query.strip()
    if not query:
        raise HTTPException(400, "Query cannot be empty")
    try:
        return {"query": query, **interpret(query, parse_query_with_llm(query))}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
