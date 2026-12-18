"""orders_tools.py : the chatbot's "hands" for looking at orders.

WHAT IS IN HERE?
Two small tools (plain Python functions):
    get_order(order_id, user_id)   -> details of ONE order that belongs to this user
    list_orders(user_id)           -> a short list of this user's orders

Later, the LangGraph agent (the "brain") will call these. Right now they are
plain functions, so we can test each one alone, without any AI.

WHERE DOES IT RUN?
On your computer, in Python. It needs the database container to be running
(docker compose up -d inside the wasel_db folder).

HOW TO TEST IT?
From the "wasel_agent" folder:
    python test_orders_tools.py

THE 4 SAFETY RULES THIS FILE FOLLOWS (they come from chatbot_rules.md):
  1. A user can only see their OWN orders. The check is done in the SQL query
     itself, so even a confused AI cannot get around it.
  2. user_id is NEVER chosen by the AI. It comes from the website login.
     (Later, the agent will pass it in secretly. The AI will not even see it.)
  3. "Not found" and "belongs to someone else" give the SAME answer, so nobody
     can find out that an order ID exists by guessing numbers.
  4. We never hand out personal info (like the receiver's email address).
"""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# db.py lives in the sibling folder "wasel_db". Python only looks in the
# current folder by default, so we add that folder to its search list.
# (This is a simple trick for now. When we put everything in Docker, we will
# arrange the folders properly and this line goes away.)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_db"))
from db import fetch_all, fetch_one  # noqa: E402  (import after the line above)

# Your customers are in Egypt, so we show times in Cairo time, not UTC.
CAIRO = ZoneInfo("Africa/Cairo")

# The biggest number the database column (INTEGER) can hold. A bigger number
# can never be a real order, and would make the database complain.
MAX_ORDER_ID = 2_147_483_647

# The exact "not found" sentences from your tracking docs (English + Arabic).
NOT_FOUND_MESSAGE = {
    "en": "I couldn't find an order with this ID. It may not have been created or confirmed. "
          "Please check the order ID and enter it again.",
    "ar": "لم أتمكن من العثور على طلب بهذا الرقم. ربما لم يتم إنشاؤه أو تأكيده. "
          "يُرجى التحقق من رقم الطلب وإدخاله مرة أخرى.",
}


def _not_found() -> dict:
    """The one answer used for 'no such order' AND 'not your order' (rule 3)."""
    return {"found": False, "message": NOT_FOUND_MESSAGE}


def _parse_order_id(raw) -> int | None:
    """Turn what the AI gave us into a clean whole number, or None if it is junk.

    The AI might pass 1003, "1003", "#1003" or "order 1003". We keep only the
    digits. Anything that is not a sensible number returns None.
    """
    # isdecimal() accepts real digits in any language (1 2 3 and Arabic ١ ٢ ٣)
    # but rejects odd symbols like "²" that int() cannot turn into a number.
    digits = "".join(ch for ch in str(raw) if ch.isdecimal())
    if not digits:
        return None
    # int() understands Arabic-Indic digits too, so "١٠٠٣" becomes 1003.
    number = int(digits)
    if number < 1 or number > MAX_ORDER_ID:
        return None
    return number


def _when(moment: datetime | None) -> str | None:
    """Show a database time as a friendly Cairo time, like '2026-12-14 15:30'."""
    if moment is None:
        return None
    return moment.astimezone(CAIRO).strftime("%Y-%m-%d %H:%M")


def get_order(order_id, user_id: int) -> dict:
    """Return the details of ONE order, but only if it belongs to `user_id`.

    Returns a dictionary:
      - not found / not yours -> {"found": False, "message": {...en, ar...}}
      - found                 -> {"found": True, "order": {...}, "history": [...]}
    """
    number = _parse_order_id(order_id)
    if number is None:
        return _not_found()

    # "WHERE order_id = %s AND sender_id = %s" is the ownership check (rule 1).
    # We ask the database for a row where BOTH are true. If the order exists
    # but belongs to another user, the database simply returns nothing.
    # %s are safe placeholders (see the SAFETY NOTE in db.py).
    row = fetch_one(
        """
        SELECT order_id, status, size_category, weight_kg, is_fragile,
               pickup_address, destination_address,
               price_egp, cancellation_fee_egp,
               created_at, confirmed_at, estimated_arrival
        FROM orders
        WHERE order_id = %s AND sender_id = %s
        """,
        (number, user_id),
    )
    if row is None:
        return _not_found()

    # The diary of this order: every status it had, oldest first.
    history = fetch_all(
        "SELECT status, changed_at FROM status_history WHERE order_id = %s ORDER BY changed_at, history_id",
        (number,),
    )

    # Build the answer by hand, field by field. We pick only what is safe and
    # useful (rule 4). Notice: receiver_email is NOT in the SELECT above, so
    # it can never leak.
    return {
        "found": True,
        "order": {
            "order_id": row["order_id"],
            "status": row["status"],
            "size": row["size_category"],
            "weight_kg": float(row["weight_kg"]),      # database gives Decimal; AI needs a normal number
            "fragile": row["is_fragile"],
            "pickup_address": row["pickup_address"],
            "destination_address": row["destination_address"],
            "price_egp": float(row["price_egp"]),
            "cancellation_fee_egp": float(row["cancellation_fee_egp"]),
            "created_at": _when(row["created_at"]),
            "confirmed_at": _when(row["confirmed_at"]),
            # The chatbot must never PROMISE an arrival time. We name the field
            # so it is obvious this is only a guess.
            "estimated_arrival_ESTIMATE_ONLY": _when(row["estimated_arrival"]),
        },
        "history": [{"status": h["status"], "at": _when(h["changed_at"])} for h in history],
    }


def list_orders(user_id: int, limit: int = 10) -> dict:
    """Return this user's most recent orders (short version).

    Useful when the user says "where is my order?" and does not know the number.
    """
    # Never let the AI ask for a huge list: keep the limit between 1 and 20.
    limit = max(1, min(int(limit), 20))

    rows = fetch_all(
        """
        SELECT order_id, status, destination_address, created_at
        FROM orders
        WHERE sender_id = %s
        ORDER BY created_at DESC
        LIMIT %s
        """,
        (user_id, limit),
    )
    return {
        "count": len(rows),
        "orders": [
            {
                "order_id": r["order_id"],
                "status": r["status"],
                "destination_address": r["destination_address"],
                "created_at": _when(r["created_at"]),
            }
            for r in rows
        ],
    }
