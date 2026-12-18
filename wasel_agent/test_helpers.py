"""test_helpers.py : puts the two "15-minute window" sample orders back to how they should be.

WHY DO WE NEED THIS?
02_seed.sql writes times like "confirmed 5 minutes ago", counted from the moment
the database was first created. A day later, order 1003 is a day old and is no
longer inside the 15-minute window. Also, a test that cancels or edits an order
changes it for the next test.

So every test that depends on the 15-minute rule starts with:

    from test_helpers import reset_window_orders
    reset_window_orders()

After that call:
    1003 (Sara) = confirmed 5 minutes ago  -> INSIDE the window  (free edit / cancel)
    1004 (Omar) = confirmed 40 minutes ago -> OUTSIDE the window (no edit, 50 EGP to cancel)
Both are back to status "confirmed", with no cancellation fee, and their original destination.

It also puts order 1002 (Sara) back in photo review: its 10-minute review started 3 minutes ago and
its sample photo is saved again, so the admin page has something to show.

The values below must match 02_seed.sql.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_db"))
from db import get_conn  # noqa: E402

# order_id: (minutes since created, minutes since confirmed, minutes until arrival, destination, price)
WINDOW_ORDERS = {
    1003: (8, 5, 40, "Zamalek, Cairo", 382.6),
    1004: (45, 40, 50, "New Cairo, Cairo", 341.0),
}


SAMPLE_PHOTO = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320"><rect width="480" height="320" fill="#2a3723"/>'
    '<rect x="150" y="90" width="180" height="140" rx="10" fill="#dcbc98"/><rect x="150" y="90" width="180" height="34" rx="10" fill="#c9a77f"/>'
    '<rect x="225" y="90" width="30" height="140" fill="#b9bba8" opacity=".7"/>'
    '<text x="240" y="285" font-size="18" text-anchor="middle" fill="#e8e5dd" font-family="sans-serif">sample photo</text></svg>'
)


def reset_review_order() -> None:
    """Put order 1002 back in photo review (10-minute timer started 3 minutes ago, photo saved)."""
    with get_conn() as conn:
        conn.execute(
            """UPDATE orders SET status = 'photo_review', created_at = now() - interval '12 minutes',
                      confirmed_at = NULL, review_started_at = now() - interval '3 minutes',
                      reject_reason = NULL, reject_note = NULL, cancellation_fee_egp = 0, updated_at = now()
                WHERE order_id = 1002"""
        )
        conn.execute("DELETE FROM status_history WHERE order_id = 1002")
        conn.execute(
            """INSERT INTO status_history (order_id, status, changed_at)
               VALUES (1002, 'created', now() - interval '12 minutes'), (1002, 'photo_review', now() - interval '3 minutes')"""
        )
        conn.execute(
            """INSERT INTO order_photos (order_id, image, mime, label, attempts)
               VALUES (1002, convert_to(%s, 'UTF8'), 'image/svg+xml', 'unclear 55%%', 3)
               ON CONFLICT (order_id) DO UPDATE SET uploaded_at = now()""",
            (SAMPLE_PHOTO,),
        )


def reset_window_orders() -> None:
    """Reset orders 1003 and 1004 (times, status, fee, destination, history)."""
    # One "with" block = one transaction: either everything is reset, or nothing is.
    with get_conn() as conn:
        for order_id, (created, confirmed, arrival, destination, price) in WINDOW_ORDERS.items():
            conn.execute(
                """
                UPDATE orders
                   SET status = 'confirmed',
                       created_at = now() - make_interval(mins => %s),
                       confirmed_at = now() - make_interval(mins => %s),
                       estimated_arrival = now() + make_interval(mins => %s),
                       cancellation_fee_egp = 0,
                       destination_address = %s,
                       price_egp = %s,
                       receiver_notified_at = CASE WHEN %s >= 15 THEN now() ELSE NULL END,
                       updated_at = now()
                 WHERE order_id = %s
                """,
                (created, confirmed, arrival, destination, price, confirmed, order_id),
            )
            # The status triggers may have added history rows during a test.
            # Delete them and write the original two lines again.
            conn.execute("DELETE FROM status_history WHERE order_id = %s", (order_id,))
            conn.execute(
                """
                INSERT INTO status_history (order_id, status, changed_at)
                VALUES (%s, 'created',   now() - make_interval(mins => %s)),
                       (%s, 'confirmed', now() - make_interval(mins => %s))
                """,
                (order_id, created, order_id, confirmed),
            )
    reset_review_order()


if __name__ == "__main__":
    reset_window_orders()
    print("Orders 1003, 1004 and 1002 reset.")
