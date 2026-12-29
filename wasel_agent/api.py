"""api.py : the door the website uses. The chat logic lives in agent.py, the order logic in site_api.py.

RUN IT (Docker database and Ollama must be running), from the wasel_agent folder:
    python -m uvicorn api:app --reload
Then open
    http://127.0.0.1:8000/        the website (the files in ../wasel_web are served from here)
    http://127.0.0.1:8000/docs    the list of API calls, to try in the browser

LOGIN
    POST /api/login  {email, password}  sets the cookie "wasel_session" (see auth.py).
    Every other call finds the user from that cookie. The chat uses the same cookie:

THE CHAT ENDPOINT
    POST /chat
    Body:    {"message": "where is my order 1003?", "session_id": "abc", "image": "data:image/jpeg;base64,..." (optional)}
    Answer:  {"reply": "...", "products": [...]}
    Without a login cookie the caller is a guest: a guest can ask questions but has no orders.
    A logged-in user has ONE saved conversation (in PostgreSQL). It survives a restart of the server and a reload
    of the page. GET /chat/history returns it, DELETE /chat/history starts a new one.

The site and the API share one address, so the browser sends the cookie by itself and no CORS is needed.
"""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import auth
from agent import chat_reply, clear_history, history
from site_api import decode_photo, router as site_router, send_due_receiver_emails

async def _email_job():
    """Every 30 seconds: email the delivery code to receivers whose order passed its 15-minute window."""
    while True:
        try:
            await asyncio.to_thread(send_due_receiver_emails)
        except Exception as error:         # the database is down for a moment: try again next round
            print(f"email job: {type(error).__name__}")
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_email_job())
    yield
    task.cancel()


app = FastAPI(title="Wasel AI", lifespan=lifespan)
app.include_router(site_router)


class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=2000)
    image: str | None = Field(default=None, max_length=1_000_000)   # optional photo, as a data URL
    lang: str = Field(default="en", pattern="^(en|ar)$")            # the website's language
    session_id: str = Field(default="default", min_length=1, max_length=100)


class ChatResponse(BaseModel):
    reply: str
    products: list[dict] = []


def current_user_id(wasel_session: str | None = Cookie(default=None)) -> int:
    """The id of the logged-in user from the session cookie, or 0 for a guest."""
    user = auth.user_from_token(wasel_session)
    return user["user_id"] if user else 0


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(body: ChatRequest, user_id: int = Depends(current_user_id)) -> ChatResponse:
    message = body.message.strip()
    image = decode_photo(body.image)[0] if body.image else None
    if not message and image is None:
        raise HTTPException(status_code=422, detail="message is empty")
    try:
        reply, found = chat_reply(message, user_id, body.session_id, remember=True, image=image, lang=body.lang)
        return ChatResponse(reply=reply, products=found)
    except Exception as error:  # Ollama or the database is down: no stack traces to the user
        print(f"chat failed: {type(error).__name__}: {error}")
        raise HTTPException(status_code=503, detail="The assistant is unavailable right now. Please try again.")


class HistoryItem(BaseModel):
    role: str
    text: str
    image: bool = False
    products: list[dict] = []


@app.get("/chat/history", response_model=list[HistoryItem])
def chat_history(user_id: int = Depends(current_user_id)) -> list[dict]:
    try:
        return history(user_id)
    except Exception as error:
        print(f"chat history failed: {type(error).__name__}: {error}")
        raise HTTPException(status_code=503, detail="The history is unavailable right now.")


@app.delete("/chat/history")
def delete_chat_history(user_id: int = Depends(current_user_id)) -> dict:
    try:
        clear_history(user_id)
    except Exception as error:
        print(f"chat history delete failed: {type(error).__name__}: {error}")
        raise HTTPException(status_code=503, detail="The history is unavailable right now.")
    return {"ok": True}


# The website. Mounted last, so the API routes above win.
SITE = Path(__file__).resolve().parent.parent / "wasel_web"
if SITE.is_dir():
    app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
