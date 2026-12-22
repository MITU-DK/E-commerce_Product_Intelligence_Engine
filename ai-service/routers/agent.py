from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from services.agent import assistant
from services.agent.model import completion
from services.search.search_service import SearchFailure, find
from services.search.snapshot import active_snapshot

router = APIRouter()


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1000)


class AgentRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=20)
    shown: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("messages")
    @classmethod
    def shopper_speaks_last(cls, messages):
        if messages[-1].role != "user" or not messages[-1].content.strip():
            raise ValueError("The last message must be from the shopper")
        return messages


@router.post("/agent")
def agent(request: AgentRequest):
    try:
        index = active_snapshot()
    except LookupError as exc:
        raise HTTPException(409, "Publish a catalog first.") from exc
    except Exception as exc:
        raise HTTPException(503, "Cannot verify the active catalog. Retry shortly.") from exc
    try:
        return assistant.reply(index, find, completion(), [m.model_dump() for m in request.messages], request.shown)
    except SearchFailure as failure:
        raise HTTPException(failure.status, failure.message) from failure
