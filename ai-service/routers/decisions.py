from fastapi import APIRouter, HTTPException

from services.search.cards import card
from services.search.decisions import Scenario, decide
from services.search.snapshot import active_snapshot

router = APIRouter()


@router.post("/decisions")
def decisions(request: Scenario):
    try:
        index = active_snapshot()
    except LookupError as exc:
        raise HTTPException(409,"Index the catalog first.") from exc
    except Exception as exc:
        raise HTTPException(503, "Cannot verify the active catalog. Retry shortly.") from exc
    if request.version and request.version != index.name:
        raise HTTPException(409,"Catalog changed. Reload the decision to use current prices.")
    result = decide(index, request)
    for option in result["options"]:
        option["product"] = card(index, option["product"])
    return result
