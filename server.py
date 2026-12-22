"""Website and API: uvicorn server:app --reload"""
import asyncio
import logging
import secrets
from collections import OrderedDict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from pydantic_ai.exceptions import AgentRunError, ModelRateLimitError

from app.agent import Chat, Deps, build_model
from app.db import open_store
from app.menu import load_menu

load_dotenv()
log = logging.getLogger("restaurant")
app = FastAPI(title="Hafsa Restaurant")
PAGE = Path(__file__).parent / "static" / "index.html"
MAX_SESSIONS = 200  # chats live in memory; the oldest is dropped first
sessions: OrderedDict[str, tuple[Chat, asyncio.Lock]] = OrderedDict()
store = None


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str = ""


def new_chat() -> Chat:
    global store
    model = build_model()
    store = store or open_store()
    return Chat(model, Deps(store=store))


@app.get("/")
def home() -> FileResponse:
    return FileResponse(PAGE)


@app.get("/api/menu")
def menu() -> list[dict]:
    groups: dict[str, list] = {}
    for item in load_menu():
        groups.setdefault(item.category, []).append(
            {"name": item.name, "price": item.price, "details": item.details})
    return [{"category": c, "items": items} for c, items in groups.items()]


@app.post("/api/chat")
async def chat(body: Message) -> dict:
    session_id = body.session_id
    if session_id not in sessions:
        try:
            created = new_chat()
        except Exception:  # missing key or database not reachable
            log.exception("Could not start a chat")
            raise HTTPException(503, "The assistant is not set up yet. Check the server log.")
        session_id = secrets.token_urlsafe(24)
        sessions[session_id] = (created, asyncio.Lock())
        while len(sessions) > MAX_SESSIONS:
            sessions.popitem(last=False)
    conversation, lock = sessions[session_id]
    sessions.move_to_end(session_id)
    try:
        async with lock:  # one message at a time per customer
            reply = await conversation.asend(body.message)
    except ModelRateLimitError:
        raise HTTPException(429, "Too many messages right now. Please wait a minute.")
    except AgentRunError:
        log.exception("AI service failed")
        raise HTTPException(502, "The assistant could not reply. Please try again.")
    return {"reply": reply, "session_id": session_id}
