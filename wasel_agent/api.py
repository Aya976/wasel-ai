"""api.py : the door the website uses. The chat logic lives in agent.py, the order logic in site_api.py.

RUN IT (Docker database and Ollama must be running), from the wasel_agent folder:
    python -m uvicorn api:app --reload
Then open
    http://127.0.0.1:8000/        the website (the files in ../wasel_web are served from here)
    http://127.0.0.1:8000/docs    the list of API calls, to try them in the browser

THE CHAT ENDPOINT
    POST /chat
    Header:  X-User-Id: 1          (leave it out for a guest: a guest has no orders)
    Body:    {"message": "where is my order 1003?", "session_id": "abc"}
    Answer:  {"reply": "..."}

!! BEFORE THIS GOES ONLINE: the X-User-Id header is a stand-in for the website's login.
   Anyone who can call this API can claim to be any user. Replace current_user_id() here and
   current_user() in site_api.py with a check of the real login session or token.
"""
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent import chat
from site_api import router as site_router

app = FastAPI(title="Wasel AI")
app.include_router(site_router)

# Only needed when the website is opened from another address (for example python -m http.server 5173).
# When the API serves the website itself (http://127.0.0.1:8000/) the browser does not need CORS at all.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-User-Id"],
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(default="default", min_length=1, max_length=100)


class ChatResponse(BaseModel):
    reply: str


def current_user_id(x_user_id: int = Header(default=0, ge=0)) -> int:
    # TODO: replace with the real login check. 0 = a guest (no orders, can still ask questions).
    return x_user_id


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(body: ChatRequest, user_id: int = Depends(current_user_id)) -> ChatResponse:
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="message is empty")
    try:
        return ChatResponse(reply=chat(message, user_id, body.session_id))
    except Exception as error:  # Ollama or the database is down: no stack traces to the user
        print(f"chat failed: {type(error).__name__}: {error}")
        raise HTTPException(status_code=503, detail="The assistant is unavailable right now. Please try again.")


# The website. Mounted last, so the API routes above win.
SITE = Path(__file__).resolve().parent.parent / "wasel_web"
if SITE.is_dir():
    app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
