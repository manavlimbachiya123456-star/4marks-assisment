from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    name: str
    email: str
    institute: str
    planner: str
    today: str


class ChatRequest(BaseModel):
    # Unknown fields such as institute_id are rejected
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)
    # The previous question, sent only when answering a clarification
    context: str | None = Field(None, max_length=500)


class ChatResponse(BaseModel):
    status: str  # ok, clarify, unanswerable or refused
    answer: str
    columns: list[str]
    rows: list[list[Any]]
    intent: str | None
    usage: dict[str, int]
