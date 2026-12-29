"""site_api.py : the API the website uses for orders, photo review, tracking and prices.

WHY IT EXISTS
The website and the chatbot must show the SAME orders. So the website does not keep orders
in the browser any more: it asks this API, and this API reads and writes the PostgreSQL
database, the same one the chatbot uses. A cancel made in the chat shows on the website and
the other way round.

HOW THE RULES STAY IN ONE PLACE
  - price        -> pricing_tools.calculate_price
  - distance     -> map_tools (shortest path on the road map)
  - cancel/edit  -> order_actions (the same preview + execute code the chatbot uses)
  - ownership    -> in SQL (sender_id), like everywhere else

LOGIN: email + password, checked in auth.py. A successful login sets an HttpOnly cookie; every call below
  finds the user from that cookie (current_user). There is no way to claim to be someone else.
!! DEMO: /orders/{id}/advance moves an order to its next status so you can watch a whole trip
   without a real car. It is switched off when the environment variable WASEL_DEMO is 0.
PHOTO CHECK: photo_check.py runs a real YOLO model (yolov8n) on the uploaded photo. The server decides,
  not the browser: a photo is looked at again when the order is created, so it cannot be swapped after the check.
!! OTP: codes are never stored. They are calculated from the order number and a secret
   (WASEL_OTP_SECRET), so the same code can be checked again later.
"""
import base64
import binascii
import hashlib
import hmac
import os
import re
import sys
import time
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_db"))
from db import fetch_all, fetch_one, get_conn  # noqa: E402

import auth  # noqa: E402
import mailer  # noqa: E402
import photo_check as yolo  # noqa: E402
import products  # noqa: E402
import order_actions as actions  # noqa: E402
from map_tools import PLACES, find_place, get_route_distance_km  # noqa: E402
from orders_tools import NOT_FOUND_MESSAGE, _parse_order_id  # noqa: E402
from pricing_tools import calculate_price  # noqa: E402

DEMO = os.getenv("WASEL_DEMO", "1") != "0"
OTP_SECRET = os.getenv("WASEL_OTP_SECRET", "dev-only-secret").encode()
MAX_PHOTO_BYTES = 700_000
REJECT_REASONS = ("prohibited", "person", "oversized", "other")
PHONE = re.compile(r"^\+?\d{8,15}$")
NEXT_STATUS = {"confirmed": "heading_to_pickup", "heading_to_pickup": "picked_up",
               "picked_up": "in_transit", "in_transit": "arrived"}
IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}

# wrong delivery codes per order: {order_id: [count, locked_until]}  (in memory, enough for the demo)
_wrong_codes: dict[int, list] = {}


# ------------------------------------------------------------------ helpers

def _fail(status: int, reason: str, en: str, ar: str | None = None) -> HTTPException:
    return HTTPException(status, {"reason": reason, "message": {"en": en, "ar": ar or en}})


def _not_found() -> HTTPException:
    return HTTPException(404, {"reason": "not_found", "message": dict(NOT_FOUND_MESSAGE)})


def otp(order_id: int, kind: str) -> str:
    """4-digit code worked out from the order number. kind is 'pickup' or 'delivery'."""
    digest = hmac.new(OTP_SECRET, f"{order_id}:{kind}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(digest[:4], 'big') % 10000:04d}"


def digits(text: str) -> str:
    return "".join(ch for ch in str(text) if ch.isdecimal())


def resolve_place(text: str) -> str | None:
    """A place id ('N1'...) or any name the map understands."""
    return text if text in PLACES else find_place(text)


def expire_reviews() -> None:
    """Reject every photo review that waited more than 10 minutes, and delete its photo."""
    with get_conn() as conn:
        rows = conn.execute(
            """UPDATE orders SET status = 'rejected', reject_reason = 'timeout'
                WHERE status = 'photo_review' AND review_started_at IS NOT NULL
                  AND clock_timestamp() - review_started_at >= interval '10 minutes'
            RETURNING order_id"""
        ).fetchall()
        for r in rows:
            conn.execute("DELETE FROM order_photos WHERE order_id = %s", (r["order_id"],))
            conn.execute("INSERT INTO photo_checks (order_id, result, reason) VALUES (%s, 'rejected', %s)",
                         (r["order_id"], "no admin answered within 10 minutes"))


def _sweep() -> None:
    expire_reviews()


router = APIRouter(prefix="/api", dependencies=[Depends(_sweep)])


def current_user(wasel_session: str | None = Cookie(default=None)) -> dict:
    """The logged-in user, found from the session cookie. 401 if there is none or it expired."""
    row = auth.user_from_token(wasel_session)
    if row is None:
        raise _fail(401, "not_logged_in", "Please log in first.", "من فضلك سجّل الدخول أولًا.")
    return row


def current_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise _fail(403, "admins_only", "This is for admins only.", "هذا للمسؤولين فقط.")
    return user


ORDER_SQL = """
    SELECT o.order_id, o.sender_id, o.receiver_email, o.receiver_notified_at, o.pickup_address, o.destination_address,
           o.size_category, o.weight_kg, o.is_fragile, o.price_egp, o.cancellation_fee_egp,
           o.first_trip_discount, o.status, o.created_at, o.confirmed_at, o.review_started_at,
           o.reject_reason, o.reject_note,
           CASE WHEN o.confirmed_at IS NULL THEN 0
                ELSE GREATEST(0, 900 - extract(epoch FROM (clock_timestamp() - o.confirmed_at))) END AS window_left,
           CASE WHEN o.review_started_at IS NULL THEN 0
                ELSE GREATEST(0, 600 - extract(epoch FROM (clock_timestamp() - o.review_started_at))) END AS review_left
      FROM orders o
"""


def _place(address: str) -> dict:
    pid = find_place(address)
    return {"id": pid, "name": PLACES[pid]["name"] if pid else {"en": address, "ar": address}}


def order_json(row: dict, history: list | None = None, owner: bool = True) -> dict:
    pickup, dest = _place(row["pickup_address"]), _place(row["destination_address"])
    out = {
        "id": row["order_id"], "status": row["status"],
        "pickup": pickup, "destination": dest,
        "distance_km": get_route_distance_km(row["pickup_address"], row["destination_address"]),
        "size": row["size_category"], "weight_kg": float(row["weight_kg"]), "fragile": row["is_fragile"],
        "price_egp": float(row["price_egp"]), "fee_egp": float(row["cancellation_fee_egp"]),
        "first_trip_discount": row["first_trip_discount"], "receiver_email": row["receiver_email"], "receiver_notified": row["receiver_notified_at"] is not None,
        "created_at": row["created_at"].isoformat(),
        "confirmed_at": row["confirmed_at"].isoformat() if row["confirmed_at"] else None,
        "window_left_s": float(row["window_left"]), "review_left_s": float(row["review_left"]),
        "reject_reason": row["reject_reason"], "reject_note": row["reject_note"],
        "sender_id": row["sender_id"],
    }
    if owner and row["status"] == "heading_to_pickup":
        out["pickup_otp"] = otp(row["order_id"], "pickup")
    if history is not None:
        out["history"] = [{"status": h["status"], "at": h["changed_at"].isoformat()} for h in history]
    return out


def _history(order_id: int) -> list:
    return fetch_all("SELECT status, changed_at FROM status_history WHERE order_id = %s ORDER BY changed_at, history_id",
                     (order_id,))


def _load_order(order_id, user: dict, conn=None, lock: bool = False) -> dict:
    """The order, if it belongs to the user (or the user is an admin). Otherwise 404."""
    oid = _parse_order_id(order_id)
    if oid is None:
        raise _not_found()
    sql = ORDER_SQL + " WHERE o.order_id = %s" + ("" if user["role"] == "admin" else " AND o.sender_id = %s")
    params = (oid,) if user["role"] == "admin" else (oid, user["user_id"])
    if conn is not None:
        row = conn.execute(sql + (" FOR UPDATE OF o" if lock else ""), params).fetchone()
    else:
        row = fetch_one(sql, params)
    if row is None:
        raise _not_found()
    return row


# ------------------------------------------------------------------ users (stand-in for login)

DEMO_PASSWORD = "Wasel@2026"          # the password of the four fake accounts in 02_seed.sql


class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=8, max_length=20)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=auth.MAX_PASSWORD + 50)


class Login(BaseModel):
    email: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=auth.MAX_PASSWORD + 50)


PASSWORD_TEXT = {
    "password_short": ("The password must be at least 8 characters.", "يجب ألا تقل كلمة المرور عن ٨ أحرف."),
    "password_long": ("The password is too long.", "كلمة المرور طويلة جدًا."),
    "password_weak": ("The password needs at least one letter and one number.", "يجب أن تحتوي كلمة المرور على حرف ورقم على الأقل."),
}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _user_json(u: dict) -> dict:
    return {"id": u["user_id"], "name": u["name"], "phone": u["phone"], "email": u["email"], "role": u["role"]}


def _start_session(response: Response, user_id: int) -> None:
    response.set_cookie(auth.COOKIE_NAME, auth.create_session(user_id), max_age=auth.SESSION_DAYS * 86400,
                        httponly=True, samesite="lax", secure=auth.COOKIE_SECURE, path="/")


@router.get("/config")
def config() -> dict:
    """What the login page may show. The demo accounts and their password are listed ONLY in demo mode."""
    out = {"demo": DEMO, "demo_accounts": [], "demo_password": None}
    if DEMO:
        out["demo_password"] = DEMO_PASSWORD
        out["demo_accounts"] = [{"name": r["name"], "email": r["email"], "role": r["role"]} for r in
                                fetch_all("SELECT name, email, role FROM users WHERE email LIKE %s ORDER BY user_id", ("%@example.com",))]
    return out


@router.post("/users", status_code=201)
def sign_up(body: NewUser, response: Response) -> dict:
    email = body.email.strip().lower()
    if not PHONE.match(re.sub(r"[\s-]", "", body.phone)) or not EMAIL.match(email):
        raise _fail(422, "invalid_user", "Enter a valid phone number and email.", "أدخل رقم هاتف وبريدًا صحيحين.")
    problem = auth.password_problem(body.password)
    if problem:
        raise _fail(422, problem, *PASSWORD_TEXT[problem])
    try:
        row = fetch_one("""INSERT INTO users (name, phone, email, password_hash) VALUES (%s, %s, %s, %s)
                           RETURNING user_id, name, phone, email, role""",
                        (body.name.strip(), body.phone.strip(), email, auth.hash_password(body.password)))
    except psycopg.errors.UniqueViolation:
        raise _fail(409, "user_exists", "This phone or email already has an account.", "هذا الهاتف أو البريد مسجل بالفعل.")
    _start_session(response, row["user_id"])
    return _user_json(row)


@router.post("/login")
def login(body: Login, response: Response) -> dict:
    email = body.email.strip().lower()
    wait = auth.locked_for(email)
    if wait:
        raise _fail(429, "locked", f"Too many wrong passwords. Try again in {wait // 60 + 1} minutes.",
                    f"محاولات كثيرة خاطئة. حاول مرة أخرى بعد {wait // 60 + 1} دقائق.")
    user = auth.check_login(email, body.password)
    if user is None:                        # the same answer for a wrong email and a wrong password
        raise _fail(401, "bad_login", "Wrong email or password.", "البريد الإلكتروني أو كلمة المرور غير صحيحة.")
    _start_session(response, user["user_id"])
    return _user_json(user)


@router.post("/logout")
def logout(response: Response, wasel_session: str | None = Cookie(default=None)) -> dict:
    auth.end_session(wasel_session)
    response.delete_cookie(auth.COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return _user_json(user)


# ------------------------------------------------------------------ price

def _quote(user_id: int, pickup: str, destination: str, size: str) -> dict:
    a, b = resolve_place(pickup), resolve_place(destination)
    if a is None or b is None:
        raise _fail(422, "not_on_map", "Delivery to this destination is not available yet.",
                    "التوصيل إلى هذه الوجهة غير متاح حتى الآن.")
    if a == b:
        raise _fail(422, "same_place", "Pickup and destination must be different places.",
                    "يجب أن يختلف مكان الاستلام عن مكان التسليم.")
    km = get_route_distance_km(PLACES[a]["address"], PLACES[b]["address"])
    first = fetch_one("SELECT count(*) AS n FROM orders WHERE sender_id = %s", (user_id,))["n"] == 0
    priced = calculate_price(km, size, first_order=first)
    if not priced["ok"]:
        raise _fail(422, priced["reason"], priced["message"])
    br = priced["breakdown"]
    return {"pickup": a, "destination": b, "distance_km": km, "first_trip": first, "size": size,
            "start_fee": br["start_fee"], "distance_fee": br["distance_fee"], "size_fee": br["size_fee"],
            "discount": br["first_order_discount"], "total": priced["price_egp"]}


@router.get("/quote")
def quote(pickup: str, destination: str, size: Literal["small", "medium", "large"] = "small",
          user: dict = Depends(current_user)) -> dict:
    return _quote(user["user_id"], pickup, destination, size)


# ------------------------------------------------------------------ photo check (real YOLO, see photo_check.py)

class PhotoIn(BaseModel):
    image: str = Field(max_length=1_000_000)      # a data URL: data:image/png;base64,....
    filename: str = Field(default="", max_length=200)
    attempts: int = Field(default=1, ge=1, le=3)


def _decode_photo(data_url: str) -> tuple[bytes, str]:
    m = re.match(r"^data:(image/[a-z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)$", data_url, re.I)
    if not m or m.group(1).lower() not in IMAGE_TYPES:
        raise _fail(422, "bad_photo", "Please upload a PNG, JPEG, WebP or GIF image.", "من فضلك ارفع صورة بصيغة PNG أو JPEG أو WebP أو GIF.")
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except binascii.Error:
        raise _fail(422, "bad_photo", "The photo could not be read.", "تعذرت قراءة الصورة.")
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        raise _fail(413, "photo_too_big", "The photo is too big.", "الصورة كبيرة جدًا.")
    return raw, m.group(1).lower()


REASON_TEXT = {
    "person": ("a person or an animal", "شخص أو حيوان"),
    "prohibited": ("a prohibited item", "غرض ممنوع"),
    "oversized": ("an oversized object", "جسم كبير الحجم"),
}


decode_photo = _decode_photo          # also used by the chat (api.py)


def check_photo(raw: bytes) -> dict:
    """Run the real YOLO check on the photo bytes. Returns {result, reason, label}."""
    try:
        return yolo.analyze(raw)
    except yolo.BadImage:
        raise _fail(422, "bad_photo", "The photo could not be read. Please upload a PNG, JPEG, WebP or GIF image.",
                    "تعذرت قراءة الصورة. من فضلك ارفع صورة بصيغة PNG أو JPEG أو WebP أو GIF.")
    except Exception as error:        # the model file is missing or YOLO crashed: never approve a photo we could not check
        print(f"photo check failed: {type(error).__name__}: {error}")
        raise _fail(503, "photo_check_down", "The photo check is unavailable right now. Please try again.",
                    "فحص الصورة غير متاح الآن. حاول مرة أخرى.")


def _public_verdict(v: dict) -> dict:
    """What the browser may see: the result, the reason and a short label (not the raw detections)."""
    return {"result": v["result"], "reason": v["reason"], "label": v["label"]}


@router.post("/photo-check")
def photo_check(photo: PhotoIn, user: dict = Depends(current_user)) -> dict:
    raw, _ = _decode_photo(photo.image)
    return _public_verdict(check_photo(raw))


# ------------------------------------------------------------------ orders

class NewOrder(BaseModel):
    pickup: str = Field(max_length=100)
    destination: str = Field(max_length=100)
    size: Literal["small", "medium", "large"]
    weight_kg: float
    fragile: bool = False
    receiver_email: str = Field(max_length=120)
    photo: PhotoIn


@router.get("/orders")
def my_orders(all: bool = False, user: dict = Depends(current_user)) -> dict:
    if all and user["role"] != "admin":
        raise _fail(403, "admins_only", "This is for admins only.", "هذا للمسؤولين فقط.")
    where = "" if all else " WHERE o.sender_id = %s"
    rows = fetch_all(ORDER_SQL + where + " ORDER BY o.created_at DESC, o.order_id DESC", () if all else (user["user_id"],))
    names = {u["user_id"]: u["name"] for u in fetch_all("SELECT user_id, name FROM users")} if all else {}
    orders = []
    for r in rows:
        item = order_json(r, owner=r["sender_id"] == user["user_id"])
        if all:
            item["sender_name"] = names.get(r["sender_id"], "")
        orders.append(item)
    return {"orders": orders}


@router.post("/orders", status_code=201)
def create_order(body: NewOrder, user: dict = Depends(current_user)) -> dict:
    if not (0 < body.weight_kg <= 3):
        raise _fail(422, "invalid_weight", "The weight must be more than 0 and at most 3 kg.", "يجب أن يكون الوزن أكبر من صفر وحتى ٣ كجم.")
    receiver_email = body.receiver_email.strip().lower()
    if not EMAIL.match(receiver_email):
        raise _fail(422, "invalid_email", "Enter a valid email address for the receiver.", "أدخل بريدًا إلكترونيًا صحيحًا للمستلم.")
    q = _quote(user["user_id"], body.pickup, body.destination, body.size)
    raw, mime = _decode_photo(body.photo.image)
    verdict = check_photo(raw)               # checked again here, so a photo cannot be swapped after the check
    if verdict["result"] == "rejected":
        en, ar = REASON_TEXT.get(verdict["reason"], ("a prohibited item", "غرض ممنوع"))
        raise _fail(422, "photo_rejected", f"Photo rejected: {en} was detected.", f"تم رفض الصورة: تم اكتشاف {ar}.")
    review = verdict["result"] == "unclear"
    if review and body.photo.attempts < 3:
        raise _fail(422, "photo_unclear", "The photo is unclear. Please take it again.", "الصورة غير واضحة. من فضلك التقطها مرة أخرى.")

    with get_conn() as conn:              # one transaction
        oid = conn.execute(
            """INSERT INTO orders (sender_id, receiver_email, pickup_address, destination_address, size_category,
                                   weight_kg, is_fragile, price_egp, first_trip_discount, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'created') RETURNING order_id""",
            (user["user_id"], receiver_email, PLACES[q["pickup"]]["address"], PLACES[q["destination"]]["address"],
             body.size, body.weight_kg, body.fragile, q["total"], q["first_trip"]),
        ).fetchone()["order_id"]
        if review:
            conn.execute("UPDATE orders SET status = 'photo_review', review_started_at = clock_timestamp() WHERE order_id = %s", (oid,))
            conn.execute("INSERT INTO order_photos (order_id, image, mime, label, attempts) VALUES (%s, %s, %s, %s, %s)",
                         (oid, raw, mime, verdict["label"], body.photo.attempts))
            conn.execute("INSERT INTO photo_checks (order_id, result, reason) VALUES (%s, 'manual_review', %s)",
                         (oid, "photo unclear after 3 attempts, an admin must look"))
        else:
            conn.execute("UPDATE orders SET status = 'confirmed' WHERE order_id = %s", (oid,))
            conn.execute("INSERT INTO photo_checks (order_id, result, reason) VALUES (%s, 'approved', %s)", (oid, verdict["label"]))
    return order_json(_load_order(oid, user), _history(oid))


@router.get("/orders/{order_id}")
def get_order(order_id: str, user: dict = Depends(current_user)) -> dict:
    row = _load_order(order_id, user)
    return order_json(row, _history(row["order_id"]), owner=row["sender_id"] == user["user_id"])


@router.post("/orders/{order_id}/pay")
def pay(order_id: str, user: dict = Depends(current_user)) -> dict:
    """Confirm and pay (demo: nothing is charged). Only for an order whose photo was approved."""
    with get_conn() as conn:
        row = conn.execute(ORDER_SQL + " WHERE o.order_id = %s AND o.sender_id = %s FOR UPDATE OF o",
                           (_parse_order_id(order_id) or 0, user["user_id"])).fetchone()
        if row is None:
            raise _not_found()
        if row["status"] != "created":
            raise _fail(409, "not_payable", "This order can't be paid now.", "لا يمكن دفع هذا الطلب الآن.")
        conn.execute("UPDATE orders SET status = 'confirmed' WHERE order_id = %s", (row["order_id"],))
    return order_json(_load_order(order_id, user), _history(row["order_id"]))


class AgreedFee(BaseModel):
    agreed_fee: int = Field(ge=0, le=1000)


class NewDestination(BaseModel):
    destination: str = Field(max_length=100)
    agreed_price: float = Field(ge=0, le=100000)


def _ok_or_404(result: dict) -> dict:
    if result.get("reason") == "not_found":
        raise HTTPException(404, {"reason": "not_found", "message": result["message"]})
    return result


@router.get("/orders/{order_id}/cancel-preview")
def cancel_preview(order_id: str, user: dict = Depends(current_user)) -> dict:
    return _ok_or_404(actions.preview_cancel(order_id, user["user_id"]))


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, body: AgreedFee, user: dict = Depends(current_user)) -> dict:
    oid = _parse_order_id(order_id)
    if oid is None:
        raise _not_found()
    return _ok_or_404(actions.execute_cancel(oid, user["user_id"], body.agreed_fee))


@router.get("/orders/{order_id}/change-preview")
def change_preview(order_id: str, destination: str, user: dict = Depends(current_user)) -> dict:
    a = resolve_place(destination)
    return _ok_or_404(actions.preview_change_destination(order_id, PLACES[a]["address"] if a else destination, user["user_id"]))


@router.post("/orders/{order_id}/change")
def change(order_id: str, body: NewDestination, user: dict = Depends(current_user)) -> dict:
    oid = _parse_order_id(order_id)
    if oid is None:
        raise _not_found()
    a = resolve_place(body.destination)
    return _ok_or_404(actions.execute_change_destination(oid, user["user_id"], PLACES[a]["address"] if a else body.destination,
                                                         body.agreed_price))


@router.post("/orders/{order_id}/advance")
def advance(order_id: str, user: dict = Depends(current_user)) -> dict:
    """DEMO ONLY: move the order to its next status (the car drives on)."""
    if not DEMO:
        raise _fail(403, "demo_off", "The demo controls are switched off.", "أدوات العرض متوقفة.")
    with get_conn() as conn:
        row = _load_order(order_id, user, conn, lock=True)
        nxt = NEXT_STATUS.get(row["status"])
        if nxt is None:
            raise _fail(409, "no_next_step", "There is no next step for this order.", "لا توجد خطوة تالية لهذا الطلب.")
        conn.execute("UPDATE orders SET status = %s WHERE order_id = %s", (nxt, row["order_id"]))
    row = _load_order(order_id, user)
    return order_json(row, _history(row["order_id"]), owner=row["sender_id"] == user["user_id"])


# ------------------------------------------------------------------ the receiver's email (see mailer.py)

NOTIFY_WINDOW_S = 900           # the 15-minute free edit and cancel window; the email goes out when it is over
_mail_failed: dict[int, float] = {}      # order id -> when the last send failed (we wait a minute before trying again)


def send_due_receiver_emails() -> int:
    """Email the delivery code to the receiver of every order whose 15-minute window is over. Returns how many were sent.

    Safe to call as often as you like: an order is emailed once (receiver_notified_at), and two callers at the same
    moment cannot both send it (FOR UPDATE SKIP LOCKED). A cancelled or rejected order is never emailed.
    """
    sent = 0
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT order_id, receiver_email FROM orders
                WHERE receiver_notified_at IS NULL AND confirmed_at IS NOT NULL
                  AND status NOT IN ('created', 'photo_review', 'cancelled', 'rejected', 'delivered', 'returned')
                  AND clock_timestamp() >= confirmed_at + make_interval(secs => %s)
                ORDER BY order_id FOR UPDATE SKIP LOCKED""", (NOTIFY_WINDOW_S,)).fetchall()
        for r in rows:
            oid = r["order_id"]
            if time.time() - _mail_failed.get(oid, 0) < 60:
                continue
            try:
                mailer.send_receiver_otp(r["receiver_email"], oid, otp(oid, "delivery"))
            except Exception as error:         # the mail server is down or refuses: try again later, never lose the order
                _mail_failed[oid] = time.time()
                print(f"receiver email for order {oid} failed: {type(error).__name__}")
                continue
            conn.execute("UPDATE orders SET receiver_notified_at = now() WHERE order_id = %s", (oid,))
            _mail_failed.pop(oid, None)
            sent += 1
    return sent


# ------------------------------------------------------------------ receiver tracking (no account)

def _tracked(order_id, email: str, conn=None, lock: bool = False) -> dict:
    """The order, only if the email is the receiver's. Same answer for 'missing' and 'wrong email'."""
    oid = _parse_order_id(order_id)
    email = (email or "").strip().lower()
    if oid is None or not email:
        raise _not_found()
    sql = ORDER_SQL + " WHERE o.order_id = %s" + (" FOR UPDATE OF o" if lock else "")
    row = conn.execute(sql, (oid,)).fetchone() if conn is not None else fetch_one(sql, (oid,))
    if row is None or not hmac.compare_digest(row["receiver_email"].lower().encode(), email.encode()):
        raise _not_found()
    return row


@router.get("/track")
def track(id: str, email: str) -> dict:
    row = _tracked(id, email)
    out = {"id": row["order_id"], "status": row["status"], "pickup": _place(row["pickup_address"]),
           "destination": _place(row["destination_address"]),
           "history": [{"status": h["status"], "at": h["changed_at"].isoformat()} for h in _history(row["order_id"])]}
    if row["status"] == "arrived":
        out["delivery_otp"] = otp(row["order_id"], "delivery")     # shown on the receiver's page (see delivery-process.md)
    return out


class Code(BaseModel):
    id: str = Field(max_length=20)
    email: str = Field(max_length=120)
    code: str = Field(min_length=1, max_length=8)


@router.post("/track/verify")
def verify_code(body: Code) -> dict:
    with get_conn() as conn:
        row = _tracked(body.id, body.email, conn, lock=True)
        oid = row["order_id"]
        state = _wrong_codes.setdefault(oid, [0, 0.0])
        if state[1] > time.time():
            raise _fail(429, "locked", "Too many wrong codes. Try again in a few minutes.", "محاولات خاطئة كثيرة. حاول مرة أخرى بعد دقائق.")
        if row["status"] != "arrived":
            raise _fail(409, "not_arrived", "The car has not arrived yet.", "السيارة لم تصل بعد.")
        if not hmac.compare_digest(body.code.strip(), otp(oid, "delivery")):
            state[0] += 1
            if state[0] >= 5:
                state[0], state[1] = 0, time.time() + 120
            raise _fail(400, "wrong_code", "Wrong code. Try again.", "كود خاطئ. حاول مرة أخرى.")
        conn.execute("UPDATE orders SET status = 'delivered' WHERE order_id = %s", (oid,))
        _wrong_codes.pop(oid, None)
    return {"ok": True, "status": "delivered"}


# ------------------------------------------------------------------ admin: photo review

class Reject(BaseModel):
    reason: Literal["prohibited", "person", "oversized", "other"]
    note: str = Field(default="", max_length=140)


def _review_rows() -> list:
    return fetch_all(
        ORDER_SQL.replace("FROM orders o", ", p.image, p.mime, p.label, p.attempts FROM orders o JOIN order_photos p USING (order_id)")
        + " WHERE o.status = 'photo_review' ORDER BY o.review_started_at")


@router.get("/admin/reviews")
def reviews(admin: dict = Depends(current_admin)) -> dict:
    names = {u["user_id"]: u["name"] for u in fetch_all("SELECT user_id, name FROM users")}
    out = []
    for r in _review_rows():
        item = order_json(r, owner=False)
        item.update(sender_name=names.get(r["sender_id"], ""), photo_label=r["label"], attempts=r["attempts"],
                    photo=f"data:{r['mime']};base64,{base64.b64encode(bytes(r['image'])).decode()}")
        out.append(item)
    return {"reviews": out}


def _decide(order_id: str, status: str, result: str, reason: str, fields: tuple = (None, None)) -> dict:
    oid = _parse_order_id(order_id)
    if oid is None:
        raise _not_found()
    with get_conn() as conn:
        row = conn.execute("SELECT status FROM orders WHERE order_id = %s FOR UPDATE", (oid,)).fetchone()
        if row is None:
            raise _not_found()
        if row["status"] != "photo_review":
            raise _fail(409, "already_decided", "Someone already decided this request.", "تم اتخاذ قرار بشأن هذا الطلب بالفعل.")
        conn.execute("UPDATE orders SET status = %s, reject_reason = %s, reject_note = %s WHERE order_id = %s",
                     (status, fields[0], fields[1], oid))
        conn.execute("DELETE FROM order_photos WHERE order_id = %s", (oid,))     # privacy: no photo after the decision
        conn.execute("INSERT INTO photo_checks (order_id, result, reason) VALUES (%s, %s, %s)", (oid, result, reason))
    return {"ok": True, "status": status}


@router.post("/admin/reviews/{order_id}/approve")
def approve(order_id: str, admin: dict = Depends(current_admin)) -> dict:
    return _decide(order_id, "created", "approved", "approved by an admin")


@router.post("/admin/reviews/{order_id}/reject")
def reject(order_id: str, body: Reject, admin: dict = Depends(current_admin)) -> dict:
    return _decide(order_id, "rejected", "rejected", f"rejected by an admin: {body.reason}", (body.reason, body.note.strip() or None))


# ------------------------------------------------------------------ products (sellers upload, buyers only view)

class NewProduct(BaseModel):
    type: str = Field(max_length=200)
    name: str = Field(max_length=300)
    description: str = Field(max_length=2000)
    price: float
    image: str = Field(max_length=1_000_000)      # a data URL


@router.get("/products")
def all_products() -> dict:
    """Anyone can look. There is no call to edit or delete a product."""
    return {"products": products.list_products()}


@router.post("/products", status_code=201)
def add_product(body: NewProduct, user: dict = Depends(current_user)) -> dict:
    raw, mime = _decode_photo(body.image)
    try:
        return products.add_product(user["user_id"], body.type, body.name, body.description, body.price, raw, mime)
    except products.BadProduct as error:
        raise _fail(422, *error.args)
    except Exception as error:        # Ollama or the image model is not available
        print(f"add product failed: {type(error).__name__}: {error}")
        raise _fail(503, "product_down", "The product could not be saved right now. Please try again.",
                    "تعذر حفظ المنتج الآن. حاول مرة أخرى.")


@router.get("/products/{product_id}/image")
def product_image(product_id: int) -> Response:
    found = products.get_image(product_id)
    if found is None:
        raise _fail(404, "not_found", "No such image.", "لا توجد صورة.")
    return Response(content=found[0], media_type=found[1], headers={"X-Content-Type-Options": "nosniff"})
