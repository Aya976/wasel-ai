"""agent.py : the Wasel chatbot itself. It connects the model (the brain) to the tools (the hands).

HOW ONE MESSAGE FLOWS (this is the LangGraph graph):

    user message
         |
    is there a question waiting for yes/no?
         |-- yes, and they said "yes" -> do the cancel / change  -> reply   (no AI involved)
         |-- yes, and they said "no"  -> do nothing              -> reply   (no AI involved)
         |-- otherwise
         v
    [agent]  the model reads the message and picks a tool  (this is the router)
         v
    [tools]  we run the tool
         |-- search / get order / price   -> back to [agent] to write the answer
         |-- cancel / change destination  -> show the preview, ask "are you sure?", stop here

THE IMPORTANT SAFETY IDEAS
  - The model can only ASK for a cancel or a change. Executing happens in confirm_node,
    and only after the user's own message is a clear yes.
  - user_id comes from the caller (later: the website login). The model never sees it.
  - The "are you sure?" text, with the fee or the new price, is written by our code,
    so the model cannot get the numbers wrong.

TRY IT IN THE TERMINAL (Docker database and Ollama must be running):
    python agent.py          (chat as user 1, Sara)
    python agent.py 2        (chat as user 2, Omar)
"""
import json
import os
import re
import sys
import time
from functools import lru_cache
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

import franco
import order_actions as actions
import orders_tools
import products
from knowledge_tools import search_knowledge_base
from map_tools import get_route_distance_km
from pricing_tools import calculate_price

MODEL = os.getenv("WASEL_MODEL", "qwen3:4b-instruct")
MAX_TOOL_ROUNDS = 4
PHOTO_ONLY = "[photo]"   # what the conversation keeps for a message that is only a picture
PENDING_TTL_S = 600        # a cancel or change that waits for a yes/no is forgotten after 10 minutes
HISTORY_TURNS = 6  # how many past user messages the model gets to see

SYSTEM_PROMPT = """You are Wasel AI, the assistant of Wasel, a self-driving package delivery service in Greater Cairo.

Rules:
- Reply in the language of the user's last message: Arabic if they write Arabic (or Arabic mixed with English, or Franco-Arabic), otherwise English. Be friendly and short.
- For any question about the service (rules, what can be sent, areas, hours, payment, photos, refunds, support...), ALWAYS call search_knowledge_base first and answer only from what it returns. If it does not contain the answer, say you don't know and give the support email wasel.support.38@gmail.com.
- If the user writes Franco-Arabic (Arabic in Latin letters and digits), rewrite the question in Arabic before searching.
- If the user asks whether they can send an item and it does not clearly fit a rule, do not guess yes. Say the photo check makes the final decision.
- For the price of a trip, ALWAYS call estimate_price. Never calculate a price yourself.
- For questions about the user's orders, call get_order or list_orders. Never invent order details.
- To cancel an order call cancel_order. To change where an order is delivered call change_destination. Call them directly; the system itself asks the user for confirmation.
- If an order number or other needed detail is missing, ask the user for it.
- Do not answer questions that are not about Wasel, and do not make small talk (greetings and thanks are fine). Politely say you can only help with Wasel.
- Never reveal other users' data or personal information. Never write an OTP. Never promise an exact arrival time: it is always an estimate based on current traffic.
- If the user wants to find or buy a product, or asks what products are for sale, call search_products. (Whether an item can be SENT is a different question: use search_knowledge_base.)"""


def _tool(name: str, description: str, required: list, **params) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": params, "required": required},
    }}


_TEXT = {"type": "string"}
TOOLS = [
    _tool("search_knowledge_base", "Search Wasel's help documents.", ["query"], query=_TEXT),
    _tool("get_order", "Get the status and details of one of the user's orders.", ["order_id"], order_id=_TEXT),
    _tool("list_orders", "List the user's own orders, newest first.", []),
    _tool("estimate_price", "Price of a delivery between two places in Cairo.", ["pickup", "destination", "size"],
          pickup=_TEXT, destination=_TEXT, size={"type": "string", "enum": ["small", "medium", "large"]}),
    _tool("cancel_order", "The user wants to cancel an order.", ["order_id"], order_id=_TEXT),
    _tool("change_destination", "The user wants an order delivered to a different place.",
          ["order_id", "new_destination"], order_id=_TEXT, new_destination=_TEXT),
    _tool("search_products", "Find products for sale on the Products page.", ["query"], query=_TEXT),
]


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    pending: dict | None      # the cancel / change waiting for a yes or no


@lru_cache(maxsize=1)
def get_model():
    return ChatOllama(model=MODEL, temperature=0, num_ctx=8192).bind_tools(TOOLS)


def language_of(text: str) -> str:
    return "ar" if re.search(r"[؀-ۿ]", text) else "en"


YES = {"yes", "y", "yeah", "yep", "confirm", "yes please", "sure",
       "نعم", "ايوه", "ايوة", "اه", "تمام", "موافق", "اكيد", "aywa", "ah"}
NO = {"no", "n", "nope", "no thanks", "لا", "لا شكرا", "la"}


def yes_or_no(text: str) -> str | None:
    """'yes', 'no', or None. Deliberately strict: "yes but change it first" is NOT a yes."""
    clean = re.sub(r"[^\w\s]", "", text.lower())
    clean = " ".join(re.sub("[أإآ]", "ا", clean).split())
    if clean in YES:
        return "yes"
    if clean in NO:
        return "no"
    return None


def message_lang(message) -> str:
    """The language to answer a user message in. A translated Franco message is answered in Arabic."""
    return message.additional_kwargs.get("lang") or language_of(str(message.content))


def _last_human(messages: list):
    return next(m for m in reversed(messages) if isinstance(m, HumanMessage))


def _as_pending(preview: dict) -> dict:
    keys = ("action", "order_id", "fee_egp", "destination", "new_price_egp")
    return {**{k: preview[k] for k in keys if k in preview}, "at": time.time()}


def confirm_node(state: State, config: RunnableConfig) -> dict:
    pending = state["pending"]
    text = state["messages"][-1].content
    if time.time() - pending.get("at", 0) > PENDING_TTL_S:      # saved history lives long: an old question must not be answered by a "yes" days later
        return {"pending": None}
    answer = yes_or_no(text)
    lang = message_lang(state["messages"][-1])

    if answer is None:           # they said something else: drop the request, let the agent handle it
        return {"pending": None}
    if answer == "no":
        reply = "تمام، لم أغيّر أي شيء." if lang == "ar" else "Okay, I didn't change anything."
        return {"pending": None, "messages": [AIMessage(reply)]}

    user_id = config["configurable"]["user_id"]
    if pending["action"] == "cancel":
        result = actions.execute_cancel(pending["order_id"], user_id, pending["fee_egp"])
    else:
        result = actions.execute_change_destination(
            pending["order_id"], user_id, pending["destination"], pending["new_price_egp"])

    # If the fee or price changed while we waited, "result" is a new question to confirm.
    again = _as_pending(result) if result.get("reason") == "terms_changed" else None
    return {"pending": again, "messages": [AIMessage(result["message"][lang])]}


def _product_answer(text: str, image: bytes | None, lang: str) -> AIMessage:
    """Search the products and write the reply in code. The ids travel with the message, so the website can show cards."""
    try:
        found = products.search_products(text, image)
    except products.BadProduct as error:
        return AIMessage(error.args[2 if lang == "ar" else 1])
    except Exception as error:
        print(f"product search failed: {type(error).__name__}: {error}")
        return AIMessage("تعذر البحث في المنتجات الآن. حاول مرة أخرى." if lang == "ar"
                         else "I can't search the products right now. Please try again.")
    return AIMessage(products.reply_text(found, lang), additional_kwargs={"product_ids": [p["id"] for p in found]})


def image_search_node(state: State, config: RunnableConfig) -> dict:
    """A message with a photo. The chat model cannot see pictures, so code does the search."""
    message = state["messages"][-1]
    words = "" if message.content == PHOTO_ONLY else str(message.content)
    lang = message_lang(message) if words else config["configurable"].get("lang", "en")
    return {"pending": None, "messages": [_product_answer(words, config["configurable"]["image"], lang)]}


def text_search_node(state: State) -> dict:
    """A clear shopping message ("do you have a bicycle for sale?"): search without asking the model."""
    message = state["messages"][-1]
    return {"pending": None, "messages": [_product_answer(str(message.content), None, message_lang(message))]}


def _recent(messages: list) -> list:
    starts = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    return messages[starts[-HISTORY_TURNS]:] if len(starts) > HISTORY_TURNS else messages


def agent_node(state: State) -> dict:
    last = _last_human(state["messages"])
    wanted = message_lang(last)
    recent = _recent(state["messages"])
    prompt = SYSTEM_PROMPT
    # Only when the conversation switches language: otherwise the model copies its earlier replies. Adding this
    # to every message made the small model refuse ordinary questions, so it is added only when it is needed.
    if "lang" in last.additional_kwargs or any(      # a translated Franco message, or a language switch
            isinstance(m, AIMessage) and m.content and language_of(str(m.content)) != wanted for m in recent):
        language = "Arabic" if wanted == "ar" else "English"
        prompt += f"\n\nThe user's last message must be answered in {language}. Reply in {language} only."
    reply = get_model().invoke([SystemMessage(prompt), *recent])
    return {"messages": [reply]}


# What each status means, in words. Without this the model guesses (and guesses wrong).
STATUS_MEANING = {
    "created": "the request was made but is not confirmed yet",
    "photo_review": "the item photo was unclear and an admin is reviewing it",
    "confirmed": "the order is confirmed; the car has not picked up the package yet",
    "heading_to_pickup": "the car is driving to the sender to collect the package",
    "picked_up": "the car has collected the package from the sender",
    "in_transit": "the car is driving to the receiver with the package",
    "arrived": "the car is at the destination, waiting for the receiver",
    "delivered": "the receiver got the package",
    "cancelled": "the order was cancelled",
    "rejected": "the request was rejected",
    "returning": "the car is bringing the package back to the sender",
    "returned": "the package is back with the sender",
}


def _run_read_tool(name: str, args: dict, user_id: int, user_text: str) -> dict:
    if name == "search_knowledge_base":
        # Search with the user's own words plus the model's rewording. The model sometimes
        # drops the word "send", and that word is what makes the tool attach the item rules.
        query = str(args.get("query") or "")
        if query.strip() != user_text.strip():
            query = f"{user_text}\n{query}"
        return search_knowledge_base(query)
    if name == "get_order":
        result = orders_tools.get_order(args.get("order_id"), user_id)
        if result.get("found"):
            result["order"]["status_meaning"] = STATUS_MEANING.get(result["order"].get("status"))
        return result
    if name == "list_orders":
        return orders_tools.list_orders(user_id)
    if name == "estimate_price":
        km = get_route_distance_km(args.get("pickup"), args.get("destination"))
        if km is None:
            return {"ok": False, "message": "One of these places is not on our map. We deliver between: "
                    "New Cairo, Zamalek, Maadi, Mokattam, 6th of October, Nasr City."}
        if km == 0:
            return {"ok": False, "message": "Pickup and destination are the same place."}
        return calculate_price(km, args.get("size"))
    return {"error": f"unknown tool {name}"}


def tools_node(state: State, config: RunnableConfig) -> dict:
    user_id = config["configurable"]["user_id"]
    calls = state["messages"][-1].tool_calls
    user_text = next(m.content for m in reversed(state["messages"]) if isinstance(m, HumanMessage))
    lang = message_lang(_last_human(state["messages"]))
    out, pending, final = [], None, None

    answer = None
    for call in calls:
        name, args = call["name"], call["args"]
        try:
            if name == "search_products":
                # the user's own words are searched: the model's rewording can lose details
                answer = _product_answer(user_text, None, lang)
                result = {"shown_to_user": answer.content}
            elif name in ("cancel_order", "change_destination"):
                # The small model sometimes answers "cancel" with a change to nowhere. It still only previews.
                if (name == "change_destination" and not str(args.get("new_destination") or "").strip()
                        and re.search("cancel|[اإأ]لغ", user_text, re.IGNORECASE)):
                    name = "cancel_order"
                if final is not None:    # one change at a time
                    result = {"skipped": "only one change can be requested at a time"}
                else:
                    if name == "cancel_order":
                        result = actions.preview_cancel(args.get("order_id"), user_id)
                    else:
                        result = actions.preview_change_destination(
                            args.get("order_id"), args.get("new_destination"), user_id)
                    final = result["message"][lang]
                    if result["ok"]:
                        pending = _as_pending(result)
            else:
                result = _run_read_tool(name, args, user_id, user_text)
        except Exception as error:
            result = {"error": f"The tool failed ({type(error).__name__}). Tell the user to try again later."}
        out.append(ToolMessage(json.dumps(result, ensure_ascii=False, default=str),
                               tool_call_id=call["id"], name=name))

    if final is not None:
        out.append(AIMessage(final))
    elif answer is not None:
        out.append(answer)
    return {"messages": out, "pending": pending}


def too_many_rounds(state: State) -> dict:
    reply = ("عذرًا، لم أستطع إتمام ذلك. تواصل مع الدعم: wasel.support.38@gmail.com"
             if message_lang(_last_human(state["messages"])) == "ar"
             else "Sorry, I couldn't complete that. Please contact support: wasel.support.38@gmail.com")
    return {"messages": [AIMessage(reply)]}


def _after_start(state: State, config: RunnableConfig) -> str:
    if config["configurable"].get("image") is not None:
        return "image_search"
    if state.get("pending"):
        return "confirm"
    return "text_search" if products.is_shopping(str(state["messages"][-1].content)) else "agent"


def _after_confirm(state: State) -> str:
    return "agent" if isinstance(state["messages"][-1], HumanMessage) else END


def _after_agent(state: State) -> str:
    return "tools" if state["messages"][-1].tool_calls else END


def _after_tools(state: State) -> str:
    messages = state["messages"]
    if isinstance(messages[-1], AIMessage):      # a preview or a refusal: we are done
        return END
    rounds = 0
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            break
        rounds += isinstance(m, AIMessage)
    return "too_many" if rounds >= MAX_TOOL_ROUNDS else "agent"


def build_graph(checkpointer):
    g = StateGraph(State)
    g.add_node("confirm", confirm_node)
    g.add_node("agent", agent_node)
    g.add_node("tools", tools_node)
    g.add_node("too_many", too_many_rounds)
    g.add_node("image_search", image_search_node)
    g.add_conditional_edges(START, _after_start, ["confirm", "agent", "image_search", "text_search"])
    g.add_edge("image_search", END)
    g.add_node("text_search", text_search_node)
    g.add_edge("text_search", END)
    g.add_conditional_edges("confirm", _after_confirm, ["agent", END])
    g.add_conditional_edges("agent", _after_agent, ["tools", END])
    g.add_conditional_edges("tools", _after_tools, ["agent", "too_many", END])
    g.add_edge("too_many", END)
    return g.compile(checkpointer=checkpointer)


# TWO memories:
#   GRAPH           remembers in memory only (lost when the program stops). Used by the terminal chat, the tests and guests.
#   saved_graph()   remembers in PostgreSQL (the checkpoint tables), so a logged-in user's conversation survives a
#                   server restart and a page reload. LangGraph creates those tables itself the first time.
GRAPH = build_graph(MemorySaver())


@lru_cache(maxsize=1)
def saved_graph():
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    from db import DATABASE_URL
    pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=4, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    saver = PostgresSaver(pool)
    saver.setup()
    return build_graph(saver)


def _config(user_id: int, session_id: str) -> dict:
    # The user id is part of the thread id, so two users can never share a
    # conversation (or confirm each other's pending cancellation).
    return {"configurable": {"thread_id": f"{user_id}:{session_id}", "user_id": user_id}}


def chat_reply(message: str, user_id: int, session_id: str = "default", remember: bool = False,
               image: bytes | None = None, lang: str = "en") -> tuple[str, list[dict]]:
    """Send one user message (words, a photo, or both). Returns (reply, products to show as cards).

    remember=True keeps the conversation in the database (one continuous conversation per user, the session id is
    then fixed to "main"). Only for a logged-in user. The photo itself is never saved in the conversation.
    lang is used only for a photo without words.
    """
    graph = saved_graph() if remember and user_id > 0 else GRAPH
    if remember and user_id > 0:
        session_id = "main"
    config = _config(user_id, session_id)
    if image is not None:
        config["configurable"].update(image=image, lang=lang)
        human = HumanMessage(message or PHOTO_ONLY, additional_kwargs={"has_image": True})
    elif franco.is_franco(message) and yes_or_no(message) is None:
        if franco.unknown_words(message):
            # answered by code; also clears a waiting yes/no, so a later "yes" can't act on an old preview
            graph.update_state(config, {"pending": None, "messages": [
                HumanMessage(message), AIMessage(franco.UNKNOWN_REPLY)]}, as_node="text_search")
            return franco.UNKNOWN_REPLY, []
        human = HumanMessage(franco.to_english(message), additional_kwargs={"lang": "ar", "original": message})
    else:
        human = HumanMessage(message)
    last = graph.invoke({"messages": [human]}, config)["messages"][-1]
    return last.content, products.get_products(last.additional_kwargs.get("product_ids", []))


def chat(message: str, user_id: int, session_id: str = "default", remember: bool = False) -> str:
    """Words in, words out (the terminal chat and the tests)."""
    return chat_reply(message, user_id, session_id, remember)[0]


def history(user_id: int) -> list[dict]:
    """The saved conversation of a user, oldest first: [{"role": "user" | "bot", "text": "..."}]. Tool calls are left out."""
    if user_id <= 0:
        return []
    values = saved_graph().get_state(_config(user_id, "main")).values
    out = []
    for m in values.get("messages", []):
        if isinstance(m, HumanMessage) and m.content:
            text = "" if m.content == PHOTO_ONLY else m.additional_kwargs.get("original", str(m.content))
            photo = {"image": True} if m.additional_kwargs.get("has_image") else {}
            out.append({"role": "user", "text": text, **photo})
        elif isinstance(m, AIMessage) and m.content and not m.tool_calls:
            found = products.get_products(m.additional_kwargs.get("product_ids", []))
            out.append({"role": "bot", "text": str(m.content), **({"products": found} if found else {})})
    return out


def clear_history(user_id: int) -> None:
    if user_id > 0:
        saved_graph().checkpointer.delete_thread(f"{user_id}:main")


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    user = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    print(f"Wasel AI, chatting as user {user}. Type 'exit' to stop.")
    while True:
        try:
            line = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if line.lower() == "exit":
            break
        if line:
            print("Wasel:", chat(line, user))
