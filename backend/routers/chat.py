"""
routers/chat.py  -  POST /api/chat: question in, answer (+ the SQL used) out.

All the agent logic lives in backend/agent/. This file only translates between HTTP and the agent.

NOTE: this endpoint has NO login check yet (Phase 2.4). It is only safe while the backend runs
on your own machine (uvicorn listens on 127.0.0.1 by default) with dummy data.
"""

from fastapi import APIRouter, HTTPException
import psycopg2

from backend.agent.loop import answer_question
from backend.llm.client import LLMError
from backend.schemas import ChatRequest

router = APIRouter(prefix="/api", tags=["chat"])


# A plain "def" (not "async def"): FastAPI runs it in a background thread, so one slow
# question (several LLM + database calls) doesn't freeze the whole server.
@router.post("/chat")
def chat(data: ChatRequest):
    # Pydantic objects -> plain dicts, the format the LLM API expects.
    history = [{"role": turn.role, "content": turn.content} for turn in data.history]

    try:
        result = answer_question(data.question, history)
    except LLMError as error:
        print("LLM error in /api/chat:", error)          # full detail in YOUR terminal only
        if error.code == "content_filter":
            raise HTTPException(status_code=400, detail="The AI content filter blocked this request. Please rephrase.")
        raise HTTPException(status_code=502, detail="The AI service is not available right now. Try again later.")
    except psycopg2.Error as error:
        # E.g. the database is unreachable while building the schema description.
        print("Database error in /api/chat:", error)
        raise HTTPException(status_code=500, detail="Database error. Check the server terminal.")

    return result.to_dict()
