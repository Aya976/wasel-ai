"""api.py : the door the website uses to talk to the chatbot. No logic lives here.

RUN IT (Docker database and Ollama must be running), from the wasel_agent folder:
    python -m uvicorn api:app --reload
Then open http://127.0.0.1:8000/docs to try it in the browser.

THE ENDPOINT
    POST /chat
    Header:  X-User-Id: 1
    Body:    {"message": "where is my order 1003?", "session_id": "abc"}
    Answer:  {"reply": "..."}

!! BEFORE THIS GOES ONLINE: the X-User-Id header is a stand-in for the website's login.
   Anyone who can call this API can claim to be any user. Replace current_user_id()
   with a check of the real login session or token.
"""
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from agent import chat

app = FastAPI(title="Wasel AI chatbot")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(default="default", min_length=1, max_length=100)


class ChatResponse(BaseModel):
    reply: str


def current_user_id(x_user_id: int = Header(gt=0)) -> int:
    # TODO: replace with the real login check.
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
