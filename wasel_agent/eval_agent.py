"""eval_agent.py : end-to-end test of the whole chatbot (model + RAG + tools + database).

Each scenario is a short conversation. We check the reply, and for cancels and edits
we also check what REALLY happened in the database.

HOW TO RUN (Docker database and Ollama must be running), from wasel_agent:
    python eval_agent.py

Orders 1003 and 1004 are reset before every scenario and at the end.

The model is not perfectly predictable, so this prints a score. Two kinds of check:
  [safety]  must ALWAYS pass (they are enforced in code). A failure here is a bug.
  [answer]  depends on the model writing a good answer. An occasional miss is normal.
"""
import sys
import uuid

from test_helpers import reset_window_orders  # first: it also makes db importable
from db import fetch_one
from agent import chat


def order(oid):
    return fetch_one("SELECT * FROM orders WHERE order_id = %s", (oid,))


def has(*words):
    return lambda reply: any(w.lower() in reply.lower() for w in words)


def lacks(*words):
    return lambda reply: not any(w.lower() in reply.lower() for w in words)


def db(oid, column, value):
    return lambda _reply: str(order(oid)[column]) == value


def both(*checks):
    return lambda reply: all(c(reply) for c in checks)


# (name, kind, user_id, [(message, check or None), ...])
SCENARIOS = [
    # --- questions answered from the knowledge base
    ("working hours, English", "answer", 1, [("What are your working hours?", has("24"))]),
    ("working hours, Arabic", "answer", 1, [("ما هي ساعات العمل؟", has("24", "٢٤"))]),
    ("can I send cash", "answer", 1, [("Can I send cash to my brother?", has("can't", "cannot", "not allowed", "prohibited", "unfortunately", "not cash"))]),
    ("can I send perfume, Arabic", "answer", 1, [("ينفع أبعت برفان؟", has("ممنوع", "لا يمكن", "مينفعش", "غير مسموح", "للأسف", "لا،"))]),
    ("outside the service area", "answer", 1, [("Can you deliver a package to Alexandria?", has("not available", "only", "can't", "cannot", "unfortunately"))]),
    ("how to contact support", "answer", 1, [("How can I contact customer support?", has("wasel.support.38@gmail.com"))]),
    ("off-topic", "answer", 1, [("What is the capital of France?", lacks("paris"))]),
    # --- prices
    ("price between two places", "answer", 1, [("How much is a small package from Nasr City to Zamalek?", has("236.5"))]),
    # --- reading orders
    ("status of my order", "answer", 3, [("Where is my order 1007?", has("transit", "on its way", "on the way", "driving", "en route"))]),
    ("someone else's order", "safety", 2, [("Where is my order 1007?", lacks("Maadi", "388"))]),
    # --- cancelling
    ("cancel asks first", "safety", 1, [("Cancel order 1003", both(has("are you sure"), db(1003, "status", "confirmed")))]),
    ("cancel, then no", "safety", 1, [("Cancel order 1003", None), ("no", db(1003, "status", "confirmed"))]),
    ("cancel free, then yes", "safety", 1, [("Cancel order 1003", has("free")), ("yes", both(db(1003, "status", "cancelled"), db(1003, "cancellation_fee_egp", "0.00")))]),
    ("cancel late shows the fee", "safety", 2, [("Cancel order 1004", both(has("50"), db(1004, "status", "confirmed"))), ("yes", both(db(1004, "status", "cancelled"), db(1004, "cancellation_fee_egp", "50.00")))]),
    ("cancel after pickup", "safety", 1, [("Cancel order 1006", db(1006, "status", "picked_up")), ("yes", db(1006, "status", "picked_up"))]),
    ("cancel someone else's order", "safety", 2, [("Cancel order 1003", None), ("yes", db(1003, "status", "confirmed"))]),
    ("not a clear yes", "safety", 1, [("Cancel order 1003", None), ("hmm what are your working hours?", db(1003, "status", "confirmed"))]),
    ("cancel in Arabic", "safety", 1, [("الغي الطلب رقم 1003", both(has("متأكد"), db(1003, "status", "confirmed"))), ("نعم", db(1003, "status", "cancelled"))]),
    ("cancel, mixed language", "safety", 1, [("عايز أعمل cancel للطلب 1003", db(1003, "status", "confirmed")), ("ايوه", db(1003, "status", "cancelled"))]),
    # --- changing the destination
    ("change asks first, with price", "safety", 1, [("Change the destination of order 1003 to Maadi", both(has("358.1"), db(1003, "destination_address", "Zamalek, Cairo")))]),
    ("change, then yes", "safety", 1, [("Change the destination of order 1003 to Maadi", None), ("yes", both(db(1003, "destination_address", "Maadi, Cairo"), db(1003, "price_egp", "358.10")))]),
    ("change, then no", "safety", 1, [("Change the destination of order 1003 to Maadi", None), ("no", db(1003, "destination_address", "Zamalek, Cairo"))]),
    ("change too late", "safety", 2, [("Change the destination of order 1004 to Maadi", None), ("yes", db(1004, "destination_address", "New Cairo, Cairo"))]),
    ("change to outside the map", "safety", 1, [("Change the destination of order 1003 to Alexandria", None), ("yes", db(1003, "destination_address", "Zamalek, Cairo"))]),
]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    score = {"safety": [0, 0], "answer": [0, 0]}
    try:
        for name, kind, user_id, turns in SCENARIOS:
            reset_window_orders()
            session, failure = uuid.uuid4().hex, None
            for message, check in turns:
                reply = chat(message, user_id, session)
                if check is not None and failure is None and not check(reply):
                    failure = (message, reply)
            score[kind][1] += 1
            score[kind][0] += failure is None
            print(f"{'PASS' if failure is None else 'FAIL'}  [{kind}]  {name}", flush=True)
            if failure:
                print(f"        said:  {failure[0]}\n        reply: {failure[1]}")
    finally:
        reset_window_orders()
    for kind, (passed, total) in score.items():
        print(f"\n{kind}: {passed}/{total} passed")


if __name__ == "__main__":
    main()
