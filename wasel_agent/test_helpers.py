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

The values below must match 02_seed.sql.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_db"))
from db import get_conn  # noqa: E402

# order_id: (minutes since created, minutes since confirmed, minutes until arrival, destination)
WINDOW_ORDERS = {
    1003: (8, 5, 40, "Zamalek, Cairo"),
    1004: (45, 40, 50, "New Cairo, Cairo"),
}


def reset_window_orders() -> None:
    """Reset orders 1003 and 1004 (times, status, fee, destination, history)."""
    # One "with" block = one transaction: either everything is reset, or nothing is.
    with get_conn() as conn:
        for order_id, (created, confirmed, arrival, destination) in WINDOW_ORDERS.items():
            conn.execute(
                """
                UPDATE orders
                   SET status = 'confirmed',
                       created_at = now() - make_interval(mins => %s),
                       confirmed_at = now() - make_interval(mins => %s),
                       estimated_arrival = now() + make_interval(mins => %s),
                       cancellation_fee_egp = 0,
                       destination_address = %s,
                       updated_at = now()
                 WHERE order_id = %s
                """,
                (created, confirmed, arrival, destination, order_id),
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


if __name__ == "__main__":
    reset_window_orders()
    print("Orders 1003 and 1004 reset.")
