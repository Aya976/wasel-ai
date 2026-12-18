"""test_chat_history.py : checks that a logged-in user's conversation is saved in PostgreSQL.

HOW TO RUN (needs the Docker database, does NOT need Ollama):
    cd wasel_agent
    python test_chat_history.py

The tests write messages straight into the saved conversation (no model is called), then read them back, also
after the "server restart" (the graph and its connection pool are created again).
"""
import sys
import time
import traceback

from test_helpers import reset_window_orders  # imports first: it also adds wasel_db to the path
from db import get_conn

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

import agent
import api
import auth

client = TestClient(api.app)
SARA, OMAR = 1, 2


def put(user_id, *messages, pending=None):
    agent.saved_graph().update_state(agent._config(user_id, "main"), {"messages": list(messages), "pending": pending})


def cookie(uid):
    return {"Cookie": f"{auth.COOKIE_NAME}={auth.create_session(uid)}"}


def wipe():
    for uid in (SARA, OMAR):
        agent.clear_history(uid)
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions")
    client.cookies.clear()


def test_history_starts_empty():
    wipe()
    assert agent.history(SARA) == []
    assert client.get("/chat/history", headers=cookie(SARA)).json() == []


def test_saved_conversation_is_read_back_in_order_without_tool_calls():
    wipe()
    put(SARA, HumanMessage("where is order 1003?"),
        AIMessage("", tool_calls=[{"name": "get_order", "args": {"order_id": 1003}, "id": "t1"}]),
        AIMessage("Order 1003 is confirmed."))
    assert agent.history(SARA) == [{"role": "user", "text": "where is order 1003?"}, {"role": "bot", "text": "Order 1003 is confirmed."}]


def test_it_survives_a_server_restart():
    wipe()
    put(SARA, HumanMessage("hello"), AIMessage("Hi Sara!"))
    agent.saved_graph().checkpointer.conn.close()          # the server stops ...
    agent.saved_graph.cache_clear()                         # ... and starts again with a new connection pool
    assert agent.history(SARA) == [{"role": "user", "text": "hello"}, {"role": "bot", "text": "Hi Sara!"}]


def test_users_never_see_each_other():
    wipe()
    put(SARA, HumanMessage("my secret question"), AIMessage("my secret answer"))
    assert agent.history(OMAR) == []
    assert client.get("/chat/history", headers=cookie(OMAR)).json() == []
    assert len(client.get("/chat/history", headers=cookie(SARA)).json()) == 2


def test_guest_has_no_saved_history():
    assert client.get("/chat/history").json() == []
    assert client.delete("/chat/history").json() == {"ok": True}
    assert agent.history(0) == []


def test_delete_starts_a_new_conversation_for_that_user_only():
    wipe()
    put(SARA, HumanMessage("a"), AIMessage("b"))
    put(OMAR, HumanMessage("c"), AIMessage("d"))
    assert client.delete("/chat/history", headers=cookie(SARA)).json() == {"ok": True}
    assert agent.history(SARA) == [] and len(agent.history(OMAR)) == 2


def test_old_cancel_question_is_forgotten_after_10_minutes():
    """A saved "are you sure?" must not be answered by a "yes" days later."""
    wipe()
    reset_window_orders()
    old = {"action": "cancel", "order_id": 1003, "fee_egp": 0, "at": time.time() - agent.PENDING_TTL_S - 5}
    out = agent.confirm_node({"pending": old, "messages": [HumanMessage("yes")]}, {"configurable": {"user_id": SARA}})
    assert out == {"pending": None}
    with get_conn() as conn:
        assert conn.execute("SELECT status FROM orders WHERE order_id = 1003").fetchone()["status"] == "confirmed"


def test_a_fresh_cancel_question_is_still_answered():
    reset_window_orders()
    fresh = {"action": "cancel", "order_id": 1003, "fee_egp": 0, "at": time.time()}
    out = agent.confirm_node({"pending": fresh, "messages": [HumanMessage("no")]}, {"configurable": {"user_id": SARA}})
    assert out["pending"] is None and out["messages"][0].content.startswith("Okay")


def test_the_memory_graph_is_separate():
    """The terminal chat and guests use the in-memory graph: nothing of theirs lands in the database."""
    assert type(agent.GRAPH.checkpointer).__name__ == "InMemorySaver" or type(agent.GRAPH.checkpointer).__name__ == "MemorySaver"
    assert type(agent.saved_graph().checkpointer).__name__ == "PostgresSaver"


if __name__ == "__main__":
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("ok  ", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    wipe()
    reset_window_orders()
    print(f"\n{'All tests passed' if not failed else str(failed) + ' FAILED'} ({len(tests)})")
    sys.exit(1 if failed else 0)
