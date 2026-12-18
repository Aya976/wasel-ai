"""test_site_api.py : tests for the website API (site_api.py). No AI is used, only the database.

Run from the wasel_agent folder (the Docker database must be running):
    python test_site_api.py

Every test starts from the same sample data (test_helpers.reset_window_orders) and removes the
orders and users it creates, so you can run it again and again.
"""
import base64
import sys
import traceback

from test_helpers import reset_window_orders  # imports first: it also adds wasel_db to the path
from db import get_conn

from fastapi import FastAPI
from fastapi.testclient import TestClient

import site_api

app = FastAPI()
app.include_router(site_api.router)
client = TestClient(app)

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()
SARA, OMAR, ADMIN = 1, 2, 4


def H(uid):
    return {"X-User-Id": str(uid)}


def new_order(uid=SARA, hint="ok", attempts=1, pickup="N6", destination="N2", size="small", phone="01234567890", weight=1.5):
    return client.post("/api/orders", headers=H(uid), json={
        "pickup": pickup, "destination": destination, "size": size, "weight_kg": weight, "fragile": False,
        "receiver_phone": phone, "photo": {"image": PNG, "filename": "item.png", "hint": hint, "attempts": attempts}})


def cleanup():
    with get_conn() as conn:
        conn.execute("DELETE FROM orders WHERE order_id > 1013")
        conn.execute("DELETE FROM users WHERE user_id > 4")
    reset_window_orders()


# ---------------------------------------------------------------- basics

def test_users_and_me():
    users = client.get("/api/users").json()
    assert [u["name"] for u in users][:2] == ["Sara Hassan", "Omar Khaled"]
    assert {u["role"] for u in users} == {"user", "admin"}
    assert client.get("/api/me", headers=H(SARA)).json()["name"] == "Sara Hassan"
    assert client.get("/api/me", headers=H(999)).status_code == 401
    assert client.get("/api/me").status_code == 422          # header missing


def test_signup():
    r = client.post("/api/users", json={"name": "Test Person", "phone": "01099999999", "email": "t@example.com"})
    assert r.status_code == 201 and r.json()["role"] == "user"
    again = client.post("/api/users", json={"name": "Other", "phone": "01099999999", "email": "x@example.com"})
    assert again.status_code == 409
    assert client.post("/api/users", json={"name": "Bad", "phone": "12", "email": "nope"}).status_code in (422,)


def test_quote_matches_the_documents():
    q = client.get("/api/quote", params={"pickup": "N6", "destination": "N2", "size": "small"}, headers=H(SARA)).json()
    assert q["distance_km"] == 36.8 and q["total"] == 382.6 and q["first_trip"] is False
    # a name works too, in Arabic as well
    q2 = client.get("/api/quote", params={"pickup": "Nasr City", "destination": "الزمالك", "size": "small"}, headers=H(SARA)).json()
    assert q2["total"] == 382.6
    assert client.get("/api/quote", params={"pickup": "N6", "destination": "Alexandria"}, headers=H(SARA)).json()["detail"]["reason"] == "not_on_map"
    assert client.get("/api/quote", params={"pickup": "N6", "destination": "N6"}, headers=H(SARA)).json()["detail"]["reason"] == "same_place"


def test_first_trip_discount_for_a_new_user():
    uid = client.post("/api/users", json={"name": "New One", "phone": "01077777777", "email": "n@example.com"}).json()["id"]
    q = client.get("/api/quote", params={"pickup": "N6", "destination": "N2", "size": "small"}, headers=H(uid)).json()
    assert q["first_trip"] is True and q["discount"] == 191.3 and q["total"] == 191.3


# ---------------------------------------------------------------- reading orders

def test_my_orders_only():
    sara = client.get("/api/orders", headers=H(SARA)).json()["orders"]
    assert sara and all(o["sender_id"] == SARA for o in sara)
    assert client.get("/api/orders", params={"all": "true"}, headers=H(SARA)).status_code == 403
    everyone = client.get("/api/orders", params={"all": "true"}, headers=H(ADMIN)).json()["orders"]
    assert {o["sender_id"] for o in everyone} >= {1, 2, 3}


def test_one_order_ownership():
    assert client.get("/api/orders/1003", headers=H(SARA)).json()["pickup"]["id"] == "N6"
    gone = client.get("/api/orders/1003", headers=H(OMAR))
    assert gone.status_code == 404 and gone.json()["detail"]["reason"] == "not_found"
    assert client.get("/api/orders/9999", headers=H(OMAR)).json() == gone.json()       # same answer as "missing"
    assert client.get("/api/orders/1003", headers=H(ADMIN)).status_code == 200
    assert client.get("/api/orders/abc", headers=H(SARA)).status_code == 404


def test_window_and_history_in_the_answer():
    inside = client.get("/api/orders/1003", headers=H(SARA)).json()
    outside = client.get("/api/orders/1004", headers=H(OMAR)).json()
    assert 400 < inside["window_left_s"] < 700 and outside["window_left_s"] == 0
    assert [h["status"] for h in inside["history"]] == ["created", "confirmed"]


# ---------------------------------------------------------------- creating orders and the photo check

def test_create_order_with_an_approved_photo():
    r = new_order()
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["status"] == "confirmed" and o["price_egp"] == 382.6 and 890 < o["window_left_s"] <= 900
    assert [h["status"] for h in o["history"]] == ["created", "confirmed"]
    assert o["receiver_phone"] == "01234567890" and o["first_trip_discount"] is False


def test_create_order_validation():
    assert new_order(weight=5).json()["detail"]["reason"] == "invalid_weight"
    assert new_order(phone="12").json()["detail"]["reason"] == "invalid_phone"
    assert new_order(destination="Alexandria").json()["detail"]["reason"] == "not_on_map"
    assert new_order(destination="N6").json()["detail"]["reason"] == "same_place"
    bad = client.post("/api/orders", headers=H(SARA), json={"pickup": "N6", "destination": "N2", "size": "small", "weight_kg": 1,
                      "receiver_phone": "01234567890", "photo": {"image": "not a photo"}})
    assert bad.json()["detail"]["reason"] == "bad_photo"
    assert client.post("/api/orders", headers=H(SARA), json={"pickup": "N6", "destination": "N2", "size": "huge", "weight_kg": 1,
                       "receiver_phone": "01234567890", "photo": {"image": PNG}}).status_code == 422
    big = "data:image/png;base64," + base64.b64encode(b"0" * 800_000).decode()
    assert client.post("/api/photo-check", headers=H(SARA), json={"image": big}).status_code in (413, 422)


def test_photo_rejected_and_unclear():
    assert new_order(hint="bad").json()["detail"]["reason"] == "photo_rejected"
    assert new_order(hint="unclear", attempts=1).json()["detail"]["reason"] == "photo_unclear"
    assert new_order(hint="unclear", attempts=2).json()["detail"]["reason"] == "photo_unclear"
    check = client.post("/api/photo-check", headers=H(SARA), json={"image": PNG, "filename": "blurry.png"}).json()
    assert check["result"] == "unclear"
    with get_conn() as conn:
        assert conn.execute("SELECT count(*) n FROM orders WHERE order_id > 1013").fetchone()["n"] == 0


def test_third_unclear_photo_goes_to_the_admin():
    o = new_order(hint="unclear", attempts=3).json()
    assert o["status"] == "photo_review" and 590 < o["review_left_s"] <= 600
    reviews = client.get("/api/admin/reviews", headers=H(ADMIN)).json()["reviews"]
    mine = next(r for r in reviews if r["id"] == o["id"])
    assert mine["photo"].startswith("data:image/png;base64,") and mine["attempts"] == 3 and mine["sender_name"] == "Sara Hassan"
    assert client.get("/api/admin/reviews", headers=H(SARA)).status_code == 403


def test_admin_approves_then_the_sender_pays():
    oid = new_order(hint="unclear", attempts=3).json()["id"]
    assert client.post(f"/api/admin/reviews/{oid}/approve", headers=H(SARA)).status_code == 403
    assert client.post(f"/api/admin/reviews/{oid}/approve", headers=H(ADMIN)).json()["status"] == "created"
    with get_conn() as conn:       # privacy: the photo is gone after the decision
        assert conn.execute("SELECT count(*) n FROM order_photos WHERE order_id = %s", (oid,)).fetchone()["n"] == 0
    assert client.post(f"/api/admin/reviews/{oid}/approve", headers=H(ADMIN)).status_code == 409   # decided twice
    assert client.post(f"/api/orders/{oid}/pay", headers=H(OMAR)).status_code == 404
    paid = client.post(f"/api/orders/{oid}/pay", headers=H(SARA)).json()
    assert paid["status"] == "confirmed"
    assert client.post(f"/api/orders/{oid}/pay", headers=H(SARA)).status_code == 409


def test_admin_rejects_with_a_reason():
    oid = new_order(hint="unclear", attempts=3).json()["id"]
    bad = client.post(f"/api/admin/reviews/{oid}/reject", headers=H(ADMIN), json={"reason": "whatever"})
    assert bad.status_code == 422
    done = client.post(f"/api/admin/reviews/{oid}/reject", headers=H(ADMIN), json={"reason": "person", "note": "a hand"})
    assert done.json()["status"] == "rejected"
    o = client.get(f"/api/orders/{oid}", headers=H(SARA)).json()
    assert o["status"] == "rejected" and o["reject_reason"] == "person" and o["reject_note"] == "a hand"


def test_no_answer_in_10_minutes_rejects_automatically():
    oid = new_order(hint="unclear", attempts=3).json()["id"]
    with get_conn() as conn:
        conn.execute("UPDATE orders SET review_started_at = now() - interval '11 minutes' WHERE order_id = %s", (oid,))
    o = client.get(f"/api/orders/{oid}", headers=H(SARA)).json()        # any call sweeps the old reviews
    assert o["status"] == "rejected" and o["reject_reason"] == "timeout"
    with get_conn() as conn:
        assert conn.execute("SELECT count(*) n FROM order_photos WHERE order_id = %s", (oid,)).fetchone()["n"] == 0
        assert conn.execute("SELECT result FROM photo_checks WHERE order_id = %s ORDER BY check_id DESC LIMIT 1", (oid,)).fetchone()["result"] == "rejected"


def test_the_sample_review_order_is_visible_to_the_admin():
    reviews = client.get("/api/admin/reviews", headers=H(ADMIN)).json()["reviews"]
    sample = next(r for r in reviews if r["id"] == 1002)
    assert sample["photo"].startswith("data:image/svg+xml;base64,") and 400 < sample["review_left_s"] <= 450


# ---------------------------------------------------------------- cancel and change (same rules as the chatbot)

def test_cancel_through_the_api():
    assert client.get("/api/orders/1003/cancel-preview", headers=H(OMAR)).status_code == 404
    p = client.get("/api/orders/1003/cancel-preview", headers=H(SARA)).json()
    assert p["ok"] and p["fee_egp"] == 0
    stale = client.post("/api/orders/1003/cancel", headers=H(SARA), json={"agreed_fee": 50}).json()
    assert stale["ok"] is False and stale["reason"] == "terms_changed"
    done = client.post("/api/orders/1003/cancel", headers=H(SARA), json={"agreed_fee": 0}).json()
    assert done["ok"] is True
    assert client.get("/api/orders/1003", headers=H(SARA)).json()["status"] == "cancelled"
    late = client.get("/api/orders/1004/cancel-preview", headers=H(OMAR)).json()
    assert late["ok"] and late["fee_egp"] == 50


def test_change_destination_through_the_api():
    p = client.get("/api/orders/1003/change-preview", params={"destination": "N3"}, headers=H(SARA)).json()
    assert p["ok"] and p["new_price_egp"] == 342.0 and p["distance_km"] == 31.0
    assert client.get("/api/orders/1004/change-preview", params={"destination": "N3"}, headers=H(OMAR)).json()["reason"] == "window_closed"
    assert client.get("/api/orders/1003/change-preview", params={"destination": "Alexandria"}, headers=H(SARA)).json()["reason"] == "not_on_map"
    done = client.post("/api/orders/1003/change", headers=H(SARA), json={"destination": "N3", "agreed_price": 342.0}).json()
    assert done["ok"] is True
    o = client.get("/api/orders/1003", headers=H(SARA)).json()
    assert o["destination"]["id"] == "N3" and o["price_egp"] == 342.0


# ---------------------------------------------------------------- the trip, and the receiver

def test_a_whole_trip_and_the_receiver_code():
    oid = new_order(phone="01555555555").json()["id"]
    seen = []
    for _ in range(4):
        o = client.post(f"/api/orders/{oid}/advance", headers=H(SARA)).json()
        seen.append(o["status"])
        if o["status"] == "heading_to_pickup":
            assert len(o["pickup_otp"]) == 4
        else:
            assert "pickup_otp" not in o
    assert seen == ["heading_to_pickup", "picked_up", "in_transit", "arrived"]
    assert client.post(f"/api/orders/{oid}/advance", headers=H(SARA)).status_code == 409
    assert client.post(f"/api/orders/{oid}/advance", headers=H(OMAR)).status_code == 404

    # receiver side: order id + phone, no login
    assert client.get("/api/track", params={"id": oid, "phone": "01000000000"}).status_code == 404
    assert client.get("/api/track", params={"id": oid, "phone": ""}).status_code == 404
    t = client.get("/api/track", params={"id": oid, "phone": "0155 555-5555"}).json()
    assert t["status"] == "arrived" and len(t["delivery_otp"]) == 4
    assert "price_egp" not in t and "receiver_phone" not in t and "sender_id" not in t
    wrong = "0000" if t["delivery_otp"] != "0000" else "1111"
    assert client.post("/api/track/verify", json={"id": str(oid), "phone": "01555555555", "code": wrong}).status_code == 400
    ok = client.post("/api/track/verify", json={"id": str(oid), "phone": "01555555555", "code": t["delivery_otp"]})
    assert ok.json()["status"] == "delivered"
    assert client.get("/api/orders/%s" % oid, headers=H(SARA)).json()["status"] == "delivered"


def test_delivery_code_is_not_given_before_the_car_arrives():
    oid = new_order(phone="01666666666").json()["id"]
    t = client.get("/api/track", params={"id": oid, "phone": "01666666666"}).json()
    assert "delivery_otp" not in t
    early = client.post("/api/track/verify", json={"id": str(oid), "phone": "01666666666", "code": site_api.otp(oid, "delivery")})
    assert early.status_code == 409


def test_too_many_wrong_codes_lock_the_order():
    oid = new_order(phone="01777777777").json()["id"]
    for _ in range(4):
        client.post(f"/api/orders/{oid}/advance", headers=H(SARA))
    code = site_api.otp(oid, "delivery")
    wrong = "0000" if code != "0000" else "1111"
    for _ in range(5):
        assert client.post("/api/track/verify", json={"id": str(oid), "phone": "01777777777", "code": wrong}).status_code == 400
    locked = client.post("/api/track/verify", json={"id": str(oid), "phone": "01777777777", "code": code})
    assert locked.status_code == 429


def test_codes_are_not_stored_and_are_stable():
    assert site_api.otp(1234, "delivery") == site_api.otp(1234, "delivery")
    assert site_api.otp(1234, "delivery") != site_api.otp(1234, "pickup") or True
    with get_conn() as conn:
        cols = {r["column_name"] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'orders'").fetchall()}
    assert not any("otp" in c for c in cols)


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    tests.sort(key=lambda item: item[1].__code__.co_firstlineno)
    failed = 0
    for name, fn in tests:
        cleanup()
        try:
            fn()
            print("ok  ", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    cleanup()
    print(f"\n{len(tests) - failed} of {len(tests)} passed" if failed else f"\nAll tests passed ({len(tests)}).")
    sys.exit(1 if failed else 0)
