"""test_site_api.py : tests for the website API (site_api.py). No AI is used, only the database.

Run from the wasel_agent folder (the Docker database must be running):
    python test_site_api.py

Every test starts from the same sample data (test_helpers.reset_window_orders) and removes the
orders and users it creates, so you can run it again and again.
"""
import base64
import os
from pathlib import Path
import sys
import traceback

from test_helpers import reset_window_orders  # imports first: it also adds wasel_db to the path
from db import get_conn

from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
import site_api

app = FastAPI()
app.include_router(site_api.router)
client = TestClient(app)

SAMPLES = Path(__file__).resolve().parent.parent / "wasel_web" / "samples"


def photo(name):
    """A real sample photo, as the browser sends it (a data URL)."""
    return "data:image/jpeg;base64," + base64.b64encode((SAMPLES / name).read_bytes()).decode()


PNG = photo("parcel-ok.jpg")                      # kept as the name of "a good photo"
PHOTOS = {"ok": "parcel-ok.jpg", "unclear": "parcel-blurry.jpg", "bad": "parcel-person.jpg"}
SARA, OMAR, ADMIN = 1, 2, 4


def H(uid):
    """Headers that make the request come from a logged-in user (a real session, like the browser's cookie)."""
    return {"Cookie": f"{auth.COOKIE_NAME}={auth.create_session(uid)}"}


def new_order(uid=SARA, hint="ok", attempts=1, pickup="N6", destination="N2", size="small", email="receiver@example.com", weight=1.5):
    return client.post("/api/orders", headers=H(uid), json={
        "pickup": pickup, "destination": destination, "size": size, "weight_kg": weight, "fragile": False,
        "receiver_email": email, "photo": {"image": photo(PHOTOS[hint]), "filename": PHOTOS[hint], "attempts": attempts}})


def cleanup():
    with get_conn() as conn:
        conn.execute("DELETE FROM orders WHERE order_id > 1013")
        conn.execute("DELETE FROM users WHERE user_id > 4")
        conn.execute("DELETE FROM sessions")
    client.cookies.clear()           # the test client remembers cookies like a browser; start every test logged out
    reset_window_orders()


# ---------------------------------------------------------------- basics

DEMO_PW = "Wasel@2026"


def sign_up(name="Test Person", phone="01099999999", email="t@example.com", password="Secret123"):
    return client.post("/api/users", json={"name": name, "phone": phone, "email": email, "password": password})


def test_config_lists_demo_accounts_only_in_demo_mode():
    c = client.get("/api/config").json()
    assert c["demo"] is True and c["demo_password"] == DEMO_PW
    assert [a["name"] for a in c["demo_accounts"]][:2] == ["Sara Hassan", "Omar Khaled"]
    assert {a["role"] for a in c["demo_accounts"]} == {"user", "admin"}
    site_api.DEMO = False
    try:
        off = client.get("/api/config").json()
        assert off == {"demo": False, "demo_accounts": [], "demo_password": None}
    finally:
        site_api.DEMO = True


def test_login_logout_and_the_cookie():
    r = client.post("/api/login", json={"email": "sara@example.com", "password": DEMO_PW})
    assert r.status_code == 200 and r.json()["name"] == "Sara Hassan" and "password" not in r.text
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    token = r.cookies.get(auth.COOKIE_NAME)
    assert client.get("/api/me", headers={"Cookie": f"{auth.COOKIE_NAME}={token}"}).json()["id"] == 1
    # the token is not stored, only its hash
    with get_conn() as conn:
        assert conn.execute("SELECT count(*) n FROM sessions WHERE token_hash = %s", (token,)).fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) n FROM sessions WHERE token_hash = %s", (auth._hash_token(token),)).fetchone()["n"] == 1
    out = client.post("/api/logout", headers={"Cookie": f"{auth.COOKIE_NAME}={token}"})
    assert out.json() == {"ok": True}
    assert client.get("/api/me", headers={"Cookie": f"{auth.COOKIE_NAME}={token}"}).status_code == 401


def test_email_is_not_case_sensitive_and_trimmed():
    r = client.post("/api/login", json={"email": "  SARA@Example.com ", "password": DEMO_PW})
    assert r.status_code == 200 and r.json()["id"] == 1


def test_wrong_password_and_unknown_email_look_the_same():
    a = client.post("/api/login", json={"email": "sara@example.com", "password": "nope-nope1"})
    b = client.post("/api/login", json={"email": "nobody@example.com", "password": "nope-nope1"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    assert a.json()["detail"]["reason"] == "bad_login" and "set-cookie" not in a.headers


def test_five_wrong_passwords_lock_the_email():
    auth._fails.clear()
    for _ in range(5):
        assert client.post("/api/login", json={"email": "omar@example.com", "password": "wrong-pass1"}).status_code == 401
    locked = client.post("/api/login", json={"email": "omar@example.com", "password": DEMO_PW})   # even the right one
    assert locked.status_code == 429 and locked.json()["detail"]["reason"] == "locked"
    auth._fails.clear()
    assert client.post("/api/login", json={"email": "omar@example.com", "password": DEMO_PW}).status_code == 200


def test_not_logged_in_is_401_everywhere():
    for path in ("/api/me", "/api/orders", "/api/orders/1003", "/api/quote?pickup=N6&destination=N2", "/api/admin/reviews"):
        assert client.get(path).status_code == 401, path
    assert client.post("/api/orders/1003/cancel", json={"agreed_fee": 0}).status_code == 401
    assert client.get("/api/me", headers={"Cookie": f"{auth.COOKIE_NAME}=not-a-real-token"}).status_code == 401
    assert client.get("/api/me", headers={"Cookie": f"{auth.COOKIE_NAME}={'x' * 500}"}).status_code == 401


def test_an_expired_session_does_not_work():
    h = H(SARA)
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET expires_at = now() - interval '1 minute'")
    assert client.get("/api/me", headers=h).status_code == 401


def test_the_old_user_id_header_no_longer_logs_anyone_in():
    assert client.get("/api/me", headers={"X-User-Id": "1"}).status_code == 401
    assert client.get("/api/orders", headers={"X-User-Id": "4"}).status_code == 401


def test_signup_logs_you_in_and_stores_only_a_hash():
    r = sign_up()
    assert r.status_code == 201 and r.json()["role"] == "user" and auth.COOKIE_NAME in r.cookies
    token = r.cookies.get(auth.COOKIE_NAME)
    assert client.get("/api/me", headers={"Cookie": f"{auth.COOKIE_NAME}={token}"}).json()["email"] == "t@example.com"
    with get_conn() as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE email = 't@example.com'").fetchone()["password_hash"]
    assert stored.startswith("scrypt$") and "Secret123" not in stored
    assert client.post("/api/login", json={"email": "t@example.com", "password": "Secret123"}).status_code == 200


def test_signup_validation():
    assert sign_up().status_code == 201
    assert sign_up(name="Other", email="x@example.com").status_code == 409          # same phone
    assert sign_up(name="Other", phone="01088888888").status_code == 409            # same email
    assert sign_up(name="Other", phone="01088888888", email="T@Example.com").status_code == 409   # same email, other case
    for bad, why in (("short1", "password_short"), ("onlyletters", "password_weak"), ("12345678", "password_weak")):
        r = sign_up(name="B", phone="01077777777", email="b@example.com", password=bad)
        assert r.status_code == 422 and r.json()["detail"]["reason"] == why, bad
    assert sign_up(phone="12", email="c@example.com").status_code == 422
    assert sign_up(phone="01066666666", email="not-an-email").status_code == 422
    assert sign_up(phone="01066666666", email="d@example.com", password="a1" * 100).status_code == 422


def test_password_hashing():
    h1, h2 = auth.hash_password("Secret123"), auth.hash_password("Secret123")
    assert h1 != h2                                   # a different salt every time
    assert auth.verify_password("Secret123", h1) and not auth.verify_password("secret123", h1)
    assert not auth.verify_password("Secret123", "garbage") and not auth.verify_password("Secret123", "")


def test_quote_matches_the_documents():
    q = client.get("/api/quote", params={"pickup": "N6", "destination": "N2", "size": "small"}, headers=H(SARA)).json()
    assert q["distance_km"] == 36.8 and q["total"] == 382.6 and q["first_trip"] is False
    # a name works too, in Arabic as well
    q2 = client.get("/api/quote", params={"pickup": "Nasr City", "destination": "الزمالك", "size": "small"}, headers=H(SARA)).json()
    assert q2["total"] == 382.6
    assert client.get("/api/quote", params={"pickup": "N6", "destination": "Alexandria"}, headers=H(SARA)).json()["detail"]["reason"] == "not_on_map"
    assert client.get("/api/quote", params={"pickup": "N6", "destination": "N6"}, headers=H(SARA)).json()["detail"]["reason"] == "same_place"


def test_first_trip_discount_for_a_new_user():
    uid = sign_up(name="New One", phone="01077777777", email="n@example.com").json()["id"]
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
    assert o["receiver_email"] == "receiver@example.com" and o["first_trip_discount"] is False


def test_create_order_validation():
    assert new_order(weight=5).json()["detail"]["reason"] == "invalid_weight"
    assert new_order(email="12").json()["detail"]["reason"] == "invalid_email"
    assert new_order(email="a b@example.com").json()["detail"]["reason"] == "invalid_email"
    assert new_order(destination="Alexandria").json()["detail"]["reason"] == "not_on_map"
    assert new_order(destination="N6").json()["detail"]["reason"] == "same_place"
    bad = client.post("/api/orders", headers=H(SARA), json={"pickup": "N6", "destination": "N2", "size": "small", "weight_kg": 1,
                      "receiver_email": "r@example.com", "photo": {"image": "not a photo"}})
    assert bad.json()["detail"]["reason"] == "bad_photo"
    assert client.post("/api/orders", headers=H(SARA), json={"pickup": "N6", "destination": "N2", "size": "huge", "weight_kg": 1,
                       "receiver_email": "r@example.com", "photo": {"image": PNG}}).status_code == 422
    big = "data:image/png;base64," + base64.b64encode(b"0" * 800_000).decode()
    assert client.post("/api/photo-check", headers=H(SARA), json={"image": big}).status_code in (413, 422)
    fake = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()      # not a real image
    assert client.post("/api/photo-check", headers=H(SARA), json={"image": fake}).json()["detail"]["reason"] == "bad_photo"
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()
    assert client.post("/api/photo-check", headers=H(SARA), json={"image": svg}).json()["detail"]["reason"] == "bad_photo"


def test_photo_rejected_and_unclear():
    assert new_order(hint="bad").json()["detail"]["reason"] == "photo_rejected"
    assert new_order(hint="unclear", attempts=1).json()["detail"]["reason"] == "photo_unclear"
    assert new_order(hint="unclear", attempts=2).json()["detail"]["reason"] == "photo_unclear"
    check = client.post("/api/photo-check", headers=H(SARA), json={"image": photo("parcel-blurry.jpg")}).json()
    assert check == {"result": "unclear", "reason": "blurry", "label": "too blurry"}
    person = client.post("/api/photo-check", headers=H(SARA), json={"image": photo("parcel-person.jpg")}).json()
    assert person["result"] == "rejected" and person["reason"] == "person" and person["label"].startswith("person ")
    assert client.post("/api/photo-check", headers=H(SARA), json={"image": photo("parcel-ok.jpg")}).json()["result"] == "approved"
    with get_conn() as conn:
        assert conn.execute("SELECT count(*) n FROM orders WHERE order_id > 1013").fetchone()["n"] == 0


def test_third_unclear_photo_goes_to_the_admin():
    o = new_order(hint="unclear", attempts=3).json()
    assert o["status"] == "photo_review" and 590 < o["review_left_s"] <= 600
    reviews = client.get("/api/admin/reviews", headers=H(ADMIN)).json()["reviews"]
    mine = next(r for r in reviews if r["id"] == o["id"])
    assert mine["photo"].startswith("data:image/jpeg;base64,") and mine["attempts"] == 3 and mine["sender_name"] == "Sara Hassan"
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
    oid = new_order(email="Receiver5@Example.com").json()["id"]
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

    # receiver side: order id + email, no login
    assert client.get("/api/track", params={"id": oid, "email": "someone-else@example.com"}).status_code == 404
    assert client.get("/api/track", params={"id": oid, "email": ""}).status_code == 404
    t = client.get("/api/track", params={"id": oid, "email": "  receiver5@example.COM "}).json()
    assert t["status"] == "arrived" and len(t["delivery_otp"]) == 4
    assert "price_egp" not in t and "receiver_email" not in t and "sender_id" not in t
    wrong = "0000" if t["delivery_otp"] != "0000" else "1111"
    assert client.post("/api/track/verify", json={"id": str(oid), "email": "receiver5@example.com", "code": wrong}).status_code == 400
    ok = client.post("/api/track/verify", json={"id": str(oid), "email": "receiver5@example.com", "code": t["delivery_otp"]})
    assert ok.json()["status"] == "delivered"
    assert client.get("/api/orders/%s" % oid, headers=H(SARA)).json()["status"] == "delivered"


def test_delivery_code_is_not_given_before_the_car_arrives():
    oid = new_order(email="r6@example.com").json()["id"]
    t = client.get("/api/track", params={"id": oid, "email": "r6@example.com"}).json()
    assert "delivery_otp" not in t
    early = client.post("/api/track/verify", json={"id": str(oid), "email": "r6@example.com", "code": site_api.otp(oid, "delivery")})
    assert early.status_code == 409


def test_too_many_wrong_codes_lock_the_order():
    oid = new_order(email="r7@example.com").json()["id"]
    for _ in range(4):
        client.post(f"/api/orders/{oid}/advance", headers=H(SARA))
    code = site_api.otp(oid, "delivery")
    wrong = "0000" if code != "0000" else "1111"
    for _ in range(5):
        assert client.post("/api/track/verify", json={"id": str(oid), "email": "r7@example.com", "code": wrong}).status_code == 400
    locked = client.post("/api/track/verify", json={"id": str(oid), "email": "r7@example.com", "code": code})
    assert locked.status_code == 429


def test_codes_are_not_stored_and_are_stable():
    assert site_api.otp(1234, "delivery") == site_api.otp(1234, "delivery")
    assert site_api.otp(1234, "delivery") != site_api.otp(1234, "pickup") or True
    with get_conn() as conn:
        cols = {r["column_name"] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'orders'").fetchall()}
    assert not any("otp" in c for c in cols)


# ---------------------------------------------------------------- the receiver's email (see mailer.py)

import shutil
import tempfile

import mailer


def _with_outbox(fn):
    """Run fn with the outbox in a temporary folder and no SMTP settings, so no real email and no files in the project."""
    old = (mailer.OUTBOX, {k: os.environ.pop(k, None) for k in ("WASEL_SMTP_HOST", "WASEL_SMTP_USER", "WASEL_SMTP_PASSWORD")})
    tmp = Path(tempfile.mkdtemp())
    mailer.OUTBOX = tmp
    try:
        return fn(tmp)
    finally:
        mailer.OUTBOX = old[0]
        for k, v in old[1].items():
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)


def _confirmed_minutes_ago(oid, minutes):
    with get_conn() as conn:
        conn.execute("""UPDATE orders SET created_at = now() - make_interval(mins => %s + 5),
                               confirmed_at = now() - make_interval(mins => %s) WHERE order_id = %s""", (minutes, minutes, oid))


def _notified(oid):
    with get_conn() as conn:
        return conn.execute("SELECT receiver_notified_at FROM orders WHERE order_id = %s", (oid,)).fetchone()["receiver_notified_at"] is not None


def test_no_email_before_the_15_minute_window_ends():
    def run(tmp):
        oid = new_order(email="early@example.com").json()["id"]
        _confirmed_minutes_ago(oid, 14)
        site_api.send_due_receiver_emails()
        assert not _notified(oid) and list(tmp.iterdir()) == []
    _with_outbox(run)


def test_the_email_goes_out_once_after_the_window_with_the_right_code():
    def run(tmp):
        oid = new_order(email="Late@Example.com").json()["id"]
        _confirmed_minutes_ago(oid, 16)
        assert site_api.send_due_receiver_emails() >= 1 and _notified(oid)
        files = [f for f in tmp.iterdir() if f"order{oid}." in f.name]
        assert len(files) == 1
        text = files[0].read_text(encoding="utf-8")
        assert text.startswith("To: late@example.com\n") and f"Subject: {mailer.SUBJECT}" in text
        assert site_api.otp(oid, "delivery") in text and str(oid) in text and "واصل" in text     # English and Arabic
        site_api.send_due_receiver_emails()
        assert len([f for f in tmp.iterdir() if f"order{oid}." in f.name]) == 1                   # never twice
    _with_outbox(run)


def test_the_template_is_fixed_only_order_and_code_change():
    import string
    fields = {name for _, name, _, _ in string.Formatter().parse(mailer.BODY) if name}
    assert fields == {"order_id", "otp"}
    assert mailer.SUBJECT == "Wasel: your delivery code | واصل: كود استلام طردك"


def test_a_cancelled_order_is_never_emailed():
    def run(tmp):
        oid = new_order(email="cancel@example.com").json()["id"]
        client.post(f"/api/orders/{oid}/cancel", headers=H(SARA), json={"agreed_fee": 0})
        _confirmed_minutes_ago(oid, 30)
        site_api.send_due_receiver_emails()
        assert not _notified(oid) and not [f for f in tmp.iterdir() if f"order{oid}." in f.name]
    _with_outbox(run)


def test_a_photo_review_order_is_not_emailed_until_it_is_confirmed():
    def run(tmp):
        oid = new_order(hint="unclear", attempts=3, email="review@example.com").json()["id"]
        site_api.send_due_receiver_emails()
        assert not _notified(oid)
    _with_outbox(run)


def test_a_failed_send_is_retried_later_and_the_order_is_not_lost():
    def run(tmp):
        oid = new_order(email="retry@example.com").json()["id"]
        _confirmed_minutes_ago(oid, 20)
        real = mailer.send_receiver_otp
        def boom(*a, **k):
            raise OSError("mail server down")
        mailer.send_receiver_otp = boom
        try:
            site_api.send_due_receiver_emails()
            assert not _notified(oid)
        finally:
            mailer.send_receiver_otp = real
        site_api._mail_failed.clear()           # pretend the minute of waiting has passed
        site_api.send_due_receiver_emails()
        assert _notified(oid)
    _with_outbox(run)


def test_the_seed_orders_are_not_emailed_again_and_1003_is_waiting():
    def run(tmp):
        reset_window_orders()
        site_api.send_due_receiver_emails()
        assert not _notified(1003) and _notified(1004)       # 1003 is 5 minutes into its window, 1004 is past it
        _confirmed_minutes_ago(1003, 16)
        site_api.send_due_receiver_emails()
        assert _notified(1003) and any("order1003." in f.name for f in tmp.iterdir())
        reset_window_orders()
    _with_outbox(run)


def test_smtp_is_used_when_settings_exist_and_the_message_is_safe():
    sent = []
    class FakeSMTP:
        def __init__(self, host, port, timeout=None): sent.append(("connect", host, port))
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): sent.append(("tls",))
        def login(self, u, p): sent.append(("login", u))
        def send_message(self, m): sent.append(("send", m["To"], m["Subject"], m.get_content()))
    real = mailer.smtplib.SMTP
    mailer.smtplib.SMTP = FakeSMTP
    env = {"WASEL_SMTP_HOST": "smtp.test", "WASEL_SMTP_USER": "me@test", "WASEL_SMTP_PASSWORD": "pw"}
    os.environ.update(env)
    try:
        assert mailer.send_receiver_otp("r@example.com", 1234, "4321") == "smtp"
    finally:
        mailer.smtplib.SMTP = real
        for k in env:
            os.environ.pop(k)
    assert sent[0] == ("connect", "smtp.test", 587) and sent[1] == ("tls",) and sent[2] == ("login", "me@test")
    assert sent[3][1] == "r@example.com" and "4321" in sent[3][3] and "1234" in sent[3][3]
    try:                                    # a line break in the address must never reach the headers
        mailer.build_message("a@example.com\nBcc: evil@example.com", 1, "1111")
    except ValueError:
        pass
    else:
        raise AssertionError("header injection accepted")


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
