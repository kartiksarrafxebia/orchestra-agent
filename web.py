from __future__ import annotations

import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from config import describe
from main import clean_answer, friendly_error
from agents.orchestra_agent import create_orchestra_agent

ROOT = Path(__file__).resolve().parent

app = FastAPI(title="Calculator Agent")
templates = Jinja2Templates(directory=ROOT / "templates")  # absolute path: works from any folder
agent = create_orchestra_agent()
sessions: dict[str, dict] = {}   # browser tab id -> {"history": [...], "pending": meeting or None}
lock = threading.Lock()          # one agent call at a time (local, single-user app)
current: dict | None = None      # session whose agent call is running (read by the confirm hook)


def session(session_id: str) -> dict:
    return sessions.setdefault(session_id, {"history": [], "pending": None})


class ChatIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)


class DecisionIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    approve: bool


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    """Render the chat page (templates/index.html)."""
    return templates.TemplateResponse(request, "index.html")

@app.post("/api/chat")
def chat(req: ChatIn):
    global current
    s = session(req.session_id)
    with lock:
        current, s["pending"] = s, None   # a new message replaces any meeting still waiting for a click
        try:
            response = agent.invoke({
                                    "messages": [{"role": "user", "content": req.message.strip()}]
                                })
            answer = response["messages"][-1].content
        except Exception as e:
            return {"error": friendly_error(e), "pending": None}
        finally:
            current = None
    return {"answer": clean_answer(answer), "pending": s["pending"]}


@app.get("/api/info")
def info():
    return {"model": describe()}


class ResetIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)


@app.post("/api/reset")
def reset(req: ResetIn):
    sessions.pop(req.session_id, None)
    return {"ok": True}
