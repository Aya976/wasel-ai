"""test_orders_tools.py : checks that get_order and list_orders behave.

HOW TO RUN (database container must be running, with the ORIGINAL sample data):
    cd wasel_agent
    python test_orders_tools.py

Each test_ function is one small question with a clear right answer.
If everything is fine you will see "All tests passed".
If one fails, Python stops and shows which "assert" was wrong.

Sample data reminder (from 02_seed.sql):
    user 1 = Sara  owns orders 1001, 1002, 1003, 1006, 1010, 1013
    user 2 = Omar  owns orders 1004, 1005, 1009, 1012
    user 3 = Mona  owns orders 1007, 1008, 1011
"""
from orders_tools import NOT_FOUND_MESSAGE, _parse_order_id, get_order, list_orders


def test_owner_sees_own_order():
    result = get_order(1003, user_id=1)
    assert result["found"] is True
    assert result["order"]["order_id"] == 1003
    assert result["order"]["status"] == "confirmed"


def test_other_user_gets_same_answer_as_missing_order():
    # Order 1003 is Sara's (user 1). Omar (user 2) must learn NOTHING about it,
    # and the answer must look exactly like an order that does not exist.
    not_yours = get_order(1003, user_id=2)
    does_not_exist = get_order(999999, user_id=2)
    assert not_yours == does_not_exist
    assert not_yours["found"] is False
    assert not_yours["message"] == NOT_FOUND_MESSAGE


def test_no_personal_info_leaks():
    text = str(get_order(1003, user_id=1))
    assert "receiver" not in text
    assert "01100000003" not in text        # the receiver's phone in the seed data
    assert "sender_id" not in text


def test_history_is_in_order():
    result = get_order(1007, user_id=3)
    statuses = [h["status"] for h in result["history"]]
    assert statuses == ["created", "confirmed", "heading_to_pickup", "picked_up", "in_transit"]


def test_cancelled_order_shows_fee():
    result = get_order(1010, user_id=1)
    assert result["order"]["status"] == "cancelled"
    assert result["order"]["cancellation_fee_egp"] == 50.0


def test_messy_ids_are_understood():
    assert _parse_order_id(1003) == 1003
    assert _parse_order_id("1003") == 1003
    assert _parse_order_id("#1003") == 1003
    assert _parse_order_id("order 1003 please") == 1003
    assert _parse_order_id("١٠٠٣") == 1003      # Arabic digits
    assert get_order("#1003", user_id=1)["found"] is True
    assert get_order("١٠٠٣", user_id=1)["found"] is True


def test_junk_ids_do_not_crash():
    for junk in ["abc", "", None, "0", "-5", "²", "99999999999999999999", "1003; DROP TABLE orders"]:
        result = get_order(junk, user_id=1)
        # "1003; DROP TABLE orders" keeps only its digits (1003) and is safe,
        # because values never get glued into the SQL. Everything else is "not found".
        if junk == "1003; DROP TABLE orders":
            assert result["found"] is True
        else:
            assert result["found"] is False, junk
    # And the table is still there:
    assert get_order(1003, user_id=1)["found"] is True


def test_list_orders_only_mine_newest_first():
    result = list_orders(user_id=1)
    ids = [o["order_id"] for o in result["orders"]]
    assert set(ids) == {1001, 1002, 1003, 1006, 1010, 1013}
    # newest first: compare with the creation times in the database (they move when the window orders are reset)
    from db import fetch_all
    expected = [r["order_id"] for r in fetch_all("SELECT order_id FROM orders WHERE sender_id = 1 ORDER BY created_at DESC")]
    assert ids == expected
    assert 1004 not in ids           # Omar's order


def test_list_orders_limit():
    assert list_orders(user_id=1, limit=2)["count"] == 2
    assert list_orders(user_id=1, limit=9999)["count"] == 6   # capped at 20, user only has 6
    assert list_orders(user_id=1, limit=0)["count"] == 1      # at least 1


def test_user_with_no_orders():
    assert list_orders(user_id=12345) == {"count": 0, "orders": []}


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"\nAll tests passed ({len(tests)}).")
