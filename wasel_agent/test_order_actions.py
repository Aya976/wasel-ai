"""test_order_actions.py : checks cancel_order, change_destination and the map distances.

HOW TO RUN (the database container must be running):
    cd wasel_agent
    python test_order_actions.py

These tests really cancel and edit orders 1003 and 1004. Both are reset before
every test and once more at the end.
"""
from test_helpers import reset_window_orders  # first: it also makes db importable
from db import fetch_one
from map_tools import find_place, get_route_distance_km
from order_actions import (execute_cancel, execute_change_destination, preview_cancel,
                           preview_change_destination)


def order(oid):
    return fetch_one("SELECT * FROM orders WHERE order_id = %s", (oid,))


# --- the map ---------------------------------------------------------------

def test_places_are_understood():
    assert find_place("Zamalek, Cairo") == "N4"
    assert find_place("الزمالك") == "N4"
    assert find_place("node 5") == "N5"
    assert find_place("node ٥") == "N5"
    assert find_place("Alexandria") is None
    assert find_place("node 12") is None
    assert find_place("Maadi or Zamalek") is None      # two places = unclear


def test_route_distances():
    assert get_route_distance_km("Nasr City", "Zamalek") == 19.5
    assert get_route_distance_km("Zamalek", "Nasr City") == 19.5   # same both ways
    assert get_route_distance_km("Nasr City", "Alexandria") is None


# --- cancel ----------------------------------------------------------------

def test_preview_cancel_changes_nothing():
    assert preview_cancel(1003, user_id=1)["ok"] is True
    assert order(1003)["status"] == "confirmed"


def test_cancel_inside_window_is_free():
    preview = preview_cancel(1003, user_id=1)
    assert preview["fee_egp"] == 0
    assert execute_cancel(1003, 1, agreed_fee=0)["ok"] is True
    assert order(1003)["status"] == "cancelled" and order(1003)["cancellation_fee_egp"] == 0


def test_cancel_outside_window_costs_50():
    assert preview_cancel(1004, user_id=2)["fee_egp"] == 50
    assert execute_cancel(1004, 2, agreed_fee=50)["ok"] is True
    assert order(1004)["status"] == "cancelled" and order(1004)["cancellation_fee_egp"] == 50


def test_fee_changed_between_question_and_yes():
    # The user was told "free", but the 15 minutes ran out before they said yes.
    result = execute_cancel(1004, 2, agreed_fee=0)
    assert result["ok"] is False and result["reason"] == "terms_changed"
    assert order(1004)["status"] == "confirmed"


def test_cannot_cancel_after_pickup():
    assert preview_cancel(1006, user_id=1)["reason"] == "already_picked_up"
    assert execute_cancel(1006, 1, agreed_fee=0)["reason"] == "already_picked_up"
    assert preview_cancel(1007, user_id=3)["reason"] == "already_picked_up"


def test_cannot_cancel_a_finished_order():
    assert preview_cancel(1009, user_id=2)["reason"] == "order_closed"
    assert preview_cancel(1010, user_id=1)["reason"] == "order_closed"


def test_unconfirmed_order_cancels_free():
    assert preview_cancel(1001, user_id=1)["fee_egp"] == 0


def test_cannot_cancel_someone_elses_order():
    assert preview_cancel(1003, user_id=2)["reason"] == "not_found"
    assert execute_cancel(1003, 2, agreed_fee=0)["reason"] == "not_found"
    assert order(1003)["status"] == "confirmed"


def test_cancelling_twice():
    assert execute_cancel(1003, 1, agreed_fee=0)["ok"] is True
    assert execute_cancel(1003, 1, agreed_fee=0)["reason"] == "order_closed"


# --- change destination ----------------------------------------------------

def test_preview_change_shows_price_and_changes_nothing():
    preview = preview_change_destination(1003, "Maadi", user_id=1)
    assert preview["ok"] is True
    assert preview["destination"] == "Maadi, Cairo" and preview["distance_km"] == 33.3
    assert preview["new_price_egp"] == 358.1
    assert order(1003)["destination_address"] == "Zamalek, Cairo"


def test_change_destination_updates_address_and_price():
    assert execute_change_destination(1003, 1, "Maadi, Cairo", agreed_price=358.1)["ok"] is True
    assert order(1003)["destination_address"] == "Maadi, Cairo"
    assert float(order(1003)["price_egp"]) == 358.1


def test_price_must_be_the_one_the_user_agreed_to():
    result = execute_change_destination(1003, 1, "Maadi, Cairo", agreed_price=1)
    assert result["reason"] == "terms_changed"
    assert order(1003)["destination_address"] == "Zamalek, Cairo"


def test_cannot_change_after_15_minutes():
    assert preview_change_destination(1004, "Maadi", user_id=2)["reason"] == "window_closed"
    assert execute_change_destination(1004, 2, "Maadi", agreed_price=1)["reason"] == "window_closed"


def test_cannot_change_outside_the_map():
    result = preview_change_destination(1003, "Alexandria", user_id=1)
    assert result["reason"] == "not_on_map"
    assert "not available yet" in result["message"]["en"]


def test_cannot_change_to_pickup_or_to_the_same_place():
    assert preview_change_destination(1003, "Nasr City", user_id=1)["reason"] == "same_as_pickup"
    assert preview_change_destination(1003, "Zamalek", user_id=1)["reason"] == "same_destination"


def test_cannot_change_unconfirmed_or_picked_up():
    assert preview_change_destination(1001, "Maadi", user_id=1)["reason"] == "not_confirmed"
    assert preview_change_destination(1006, "Maadi", user_id=1)["reason"] == "wrong_status"


def test_cannot_change_someone_elses_order():
    assert preview_change_destination(1003, "Maadi", user_id=2)["reason"] == "not_found"


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    try:
        for name, fn in tests:
            reset_window_orders()
            fn()
            print("ok  ", name)
    finally:
        reset_window_orders()
    print(f"\nAll tests passed ({len(tests)}).")
