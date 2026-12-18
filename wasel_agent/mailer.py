"""mailer.py : the one email Wasel sends: the delivery code (OTP) to the receiver.

WHEN IS IT SENT?
  Once per order, when the free 15-minute edit and cancel window after confirmation is over and the order is still
  going ahead (see send_due_receiver_emails in site_api.py). Only the receiver gets an email, the sender gets none.

THE TEMPLATE IS FIXED
  The subject and the text never change. Only the order number and the code are filled in. The text is in English
  and Arabic in the same email.

TWO WAYS TO SEND
  1. Real email (SMTP), when these settings exist in wasel_db/.env (or in the environment):
         WASEL_SMTP_HOST=smtp.gmail.com
         WASEL_SMTP_PORT=587                  (optional, 587 is the default; STARTTLS is used)
         WASEL_SMTP_USER=your.address@gmail.com
         WASEL_SMTP_PASSWORD=an-app-password   (a Gmail "app password", NOT your normal password)
         WASEL_MAIL_FROM=your.address@gmail.com   (optional, defaults to the user)
  2. Outbox (no settings): the email is written to a text file in wasel_agent/outbox/ instead. Nothing leaves your
     computer. That is how the demo works with no email account. The outbox folder is not on GitHub.

The password is only ever read from the environment. It is never in the code and never printed.
"""
import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
OUTBOX = HERE / "outbox"
load_dotenv(HERE.parent / "wasel_db" / ".env")          # the same .env file that holds the database password

SUBJECT = "Wasel: your delivery code | واصل: كود استلام طردك"

BODY = """\
Hello,

A Wasel package is on its way to you.
Your delivery code (OTP) for order {order_id} is:

    {otp}

When the Wasel car arrives, type this code on the car's keypad and the car will open.
You can also follow the delivery on the Wasel website: open the tracking page and enter the order number and this email address.

Do not share this code with anyone else.

------------------------------------------------------------

مرحبًا،

هناك طرد من واصل في طريقه إليك.
كود الاستلام (OTP) الخاص بالطلب رقم {order_id} هو:

    {otp}

عندما تصل سيارة واصل، اكتب هذا الكود على لوحة مفاتيح السيارة وسيُفتح الباب.
يمكنك أيضًا متابعة التوصيل على موقع واصل: افتح صفحة التتبع وأدخل رقم الطلب وهذا البريد الإلكتروني.

لا تشارك هذا الكود مع أي شخص.

Wasel | واصل
"""


def smtp_settings() -> dict | None:
    host, user, password = (os.getenv("WASEL_SMTP_HOST"), os.getenv("WASEL_SMTP_USER"), os.getenv("WASEL_SMTP_PASSWORD"))
    if not (host and user and password):
        return None
    return {"host": host, "port": int(os.getenv("WASEL_SMTP_PORT", "587")), "user": user, "password": password,
            "sender": os.getenv("WASEL_MAIL_FROM") or user}


def build_message(to_email: str, order_id: int, otp_code: str, sender: str = "wasel@localhost") -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = SUBJECT
    msg["From"] = sender
    msg["To"] = to_email                   # EmailMessage refuses line breaks in headers, so no header injection
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="wasel.local")
    msg.set_content(BODY.format(order_id=order_id, otp=otp_code))
    return msg


def send_receiver_otp(to_email: str, order_id: int, otp_code: str) -> str:
    """Send the delivery code. Returns "smtp" (really sent) or "outbox" (written to a file). Raises on a send error."""
    settings = smtp_settings()
    if settings is None:
        OUTBOX.mkdir(exist_ok=True)
        text = f"To: {to_email}\nSubject: {SUBJECT}\nDate: {formatdate(localtime=True)}\n\n" + BODY.format(order_id=order_id, otp=otp_code)
        (OUTBOX / f"{time.strftime('%Y%m%d-%H%M%S')}-order{order_id}.txt").write_text(text, encoding="utf-8")   # readable, Arabic included
        return "outbox"
    msg = build_message(to_email, order_id, otp_code, settings["sender"])
    with smtplib.SMTP(settings["host"], settings["port"], timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings["user"], settings["password"])
        smtp.send_message(msg)
    return "smtp"
