"""auth.py : passwords and login sessions. The ONE place that decides "who is this person?".

HOW LOGIN WORKS
  1. The person sends email + password to POST /api/login.
  2. We check the password against the stored hash (scrypt, a slow hash made for passwords).
  3. If it is right we make a random session token, store only its SHA-256 hash in the table
     `sessions`, and give the token to the browser in a cookie.
  4. On every later request the browser sends the cookie back. We hash it, find the session,
     and know the user. Logging out deletes the session row.

WHY THIS WAY
  - The real password is never stored, only a salted scrypt hash.
  - The session token is never stored either, only its hash, so a copy of the database cannot be
    used to log in.
  - The cookie is HttpOnly (JavaScript on the page cannot read it, so a script injected into the
    page cannot steal it) and SameSite=Lax (other websites cannot make the browser send it with a POST).
  - Too many wrong passwords lock that email for a few minutes (kept in memory, enough for one server).

!! Before going online: serve the site over HTTPS and set WASEL_COOKIE_SECURE=1 so the cookie is Secure.
"""
import base64
import hashlib
import hmac
import os
import re
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_db"))
from db import fetch_one, get_conn  # noqa: E402

COOKIE_NAME = "wasel_session"
SESSION_DAYS = 7
COOKIE_SECURE = os.getenv("WASEL_COOKIE_SECURE", "0") == "1"
MIN_PASSWORD = 8
MAX_PASSWORD = 128
MAX_FAILS = 5
LOCK_SECONDS = 300

# scrypt settings: n=2**14 is the usual interactive-login setting (about 16 MB of memory, tens of ms).
_N, _R, _P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=64 * 1024 * 1024)
    b = lambda x: base64.b64encode(x).decode()
    return f"scrypt${_N}${_R}${_P}${b(salt)}${b(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=64 * 1024 * 1024, dklen=len(expected))
        return hmac.compare_digest(got, expected)
    except Exception:
        return False


# A real hash of a random password: used when the email does not exist, so a wrong email takes
# the same time as a wrong password (nobody can find out which emails have accounts).
_DUMMY = hash_password(secrets.token_urlsafe(16))


def password_problem(password: str) -> str | None:
    """None if the password is acceptable, otherwise a short reason code."""
    if len(password) < MIN_PASSWORD:
        return "password_short"
    if len(password) > MAX_PASSWORD:
        return "password_long"
    if not (re.search(r"[A-Za-z؀-ۿ]", password) and re.search(r"\d", password)):
        return "password_weak"           # needs at least one letter and one digit
    return None


# ------------------------------------------------------------------ sessions

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < now()")        # tidy up old ones
        conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + make_interval(days => %s))",
                     (_hash_token(token), user_id, SESSION_DAYS))
    return token


def user_from_token(token: str | None) -> dict | None:
    if not token or len(token) > 200:
        return None
    return fetch_one(
        """SELECT u.user_id, u.name, u.phone, u.email, u.role
             FROM sessions s JOIN users u USING (user_id)
            WHERE s.token_hash = %s AND s.expires_at > now()""",
        (_hash_token(token),))


def end_session(token: str | None) -> None:
    if token:
        with get_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_hash_token(token),))


def end_all_sessions(user_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))


# ------------------------------------------------------------------ login with a lock after too many failures

_fails: dict[str, list] = {}       # email -> [count, locked_until]


def locked_for(email: str) -> int:
    """Seconds left of the lock for this email (0 = not locked)."""
    state = _fails.get(email)
    return max(0, int(state[1] - time.time())) if state and state[1] > time.time() else 0


def check_login(email: str, password: str) -> dict | None:
    """The user (dict) if the email and password are right, otherwise None. Counts failures."""
    email = email.strip().lower()
    row = fetch_one("SELECT user_id, name, phone, email, role, password_hash FROM users WHERE lower(email) = %s", (email,))
    ok = verify_password(password, row["password_hash"] if row else _DUMMY) and row is not None
    state = _fails.setdefault(email, [0, 0.0])
    if ok:
        _fails.pop(email, None)
        row.pop("password_hash")
        return row
    state[0] += 1
    if state[0] >= MAX_FAILS:
        state[0], state[1] = 0, time.time() + LOCK_SECONDS
    if len(_fails) > 5000:             # never let this grow without limit
        _fails.clear()
    return None
