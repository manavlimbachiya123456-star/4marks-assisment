import logging

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.agent.graph import ask
from app.schemas import ChatRequest, ChatResponse
from app.security import CurrentUser, current_user

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger(__name__)


@router.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest, user: CurrentUser = Depends(current_user)):
    question = body.question.strip()
    if body.context:
        question = f"{body.context.strip()} - {question}"
    try:
        return ask(question, user.institute_id, user.institute_name)
    except PyMongoError:
        log.exception("Database error")
        raise HTTPException(503, "Cannot read the database right now. Check that MongoDB is running, then try again.")
    except Exception:
        log.exception("Chat failed")
        raise HTTPException(502, "The AI service could not process that. Please try again.")
