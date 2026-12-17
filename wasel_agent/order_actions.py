"""order_actions.py : the two tools that CHANGE an order: cancel_order and change_destination.

Because they change data, each one is split in two steps:

    preview_...  checks the rules and says what WOULD happen. Changes nothing.
    execute_...  does it. Called only AFTER the user answered "yes" to the preview.

The AI model is only ever given the preview step (see agent.py). The execute step
is called by our own code, so a confused model cannot cancel or edit anything.

execute_... checks all the rules AGAIN, with the order row locked, because time
passes between the question and the "yes" (the 15 minutes may have run out, or the
car may have picked up the package). If the fee or price is no longer the one the
user agreed to, it changes nothing and returns a new preview instead.

THE RULES (from wasel_kb/docs and chatbot_rules.md):
    cancel:  not confirmed yet                      -> free
             confirmed, within 15 minutes           -> free
             confirmed, after 15 minutes, no pickup -> 50 EGP
             car has the package, or order is over  -> refused
    change:  only a confirmed order, within 15 minutes, before pickup,
             and only to a place on the map.
"""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_db"))
from db import get_conn  # noqa: E402

from map_tools import PLACES, find_place, get_route_distance_km  # noqa: E402
from orders_tools import NOT_FOUND_MESSAGE, _parse_order_id  # noqa: E402
from pricing_tools import calculate_price  # noqa: E402

CANCELLATION_FEE = 50
NOT_CONFIRMED_YET = {"created", "photo_review"}
CONFIRMED_NO_PICKUP = {"confirmed", "heading_to_pickup"}
CAR_HAS_PACKAGE = {"picked_up", "in_transit", "arrived", "returning"}


def _refuse(reason: str, en: str, ar: str) -> dict:
    return {"ok": False, "reason": reason, "message": {"en": en, "ar": ar}}


def _not_found() -> dict:
    return {"ok": False, "reason": "not_found", "message": dict(NOT_FOUND_MESSAGE)}


def _load(conn, order_id: int, user_id: int, lock: bool):
    # Ownership is part of the query: someone else's order simply is not found.
    # "in_window" is worked out by the database, so there is one clock for everything.
    sql = """
        SELECT order_id, status, pickup_address, destination_address, size_category, price_egp,
               confirmed_at IS NOT NULL AND clock_timestamp() - confirmed_at <= interval '15 minutes'
                   AS in_window
          FROM orders
         WHERE order_id = %s AND sender_id = %s
    """
    return conn.execute(sql + (" FOR UPDATE" if lock else ""), (order_id, user_id)).fetchone()


# ---------------------------------------------------------------- cancel_order

def _check_cancel(row) -> dict:
    if row is None:
        return _not_found()
    status, oid = row["status"], row["order_id"]
    if status in CAR_HAS_PACKAGE:
        return _refuse("already_picked_up",
                       f"Order {oid} can't be cancelled because the car has already picked up the package.",
                       f"لا يمكن إلغاء الطلب {oid} لأن السيارة استلمت الطرد بالفعل.")
    if status not in NOT_CONFIRMED_YET | CONFIRMED_NO_PICKUP:
        return _refuse("order_closed",
                       f"Order {oid} can't be cancelled because it is already {status}.",
                       f"لا يمكن إلغاء الطلب {oid} لأنه منتهي بالفعل.")
    free = status in NOT_CONFIRMED_YET or row["in_window"]
    fee = 0 if free else CANCELLATION_FEE
    if free:
        en = f"Are you sure you want to cancel order {oid}? Cancelling is free. (yes / no)"
        ar = f"هل أنت متأكد أنك تريد إلغاء الطلب {oid}؟ الإلغاء مجاني. (نعم / لا)"
    else:
        en = (f"Are you sure you want to cancel order {oid}? More than 15 minutes have passed, "
              f"so a {fee} EGP cancellation fee will be charged. (yes / no)")
        ar = (f"هل أنت متأكد أنك تريد إلغاء الطلب {oid}؟ مر أكثر من 15 دقيقة، "
              f"لذلك سيتم خصم رسوم إلغاء {fee} جنيه. (نعم / لا)")
    return {"ok": True, "action": "cancel", "order_id": oid, "fee_egp": fee,
            "message": {"en": en, "ar": ar}}


def preview_cancel(order_id, user_id: int) -> dict:
    oid = _parse_order_id(order_id)
    if oid is None:
        return _not_found()
    with get_conn() as conn:
        return _check_cancel(_load(conn, oid, user_id, lock=False))


def execute_cancel(order_id: int, user_id: int, agreed_fee: int) -> dict:
    with get_conn() as conn:            # one transaction
        check = _check_cancel(_load(conn, order_id, user_id, lock=True))
        if not check["ok"]:
            return check
        if check["fee_egp"] != agreed_fee:
            return {**check, "ok": False, "reason": "terms_changed"}
        conn.execute(
            "UPDATE orders SET status = 'cancelled', cancellation_fee_egp = %s, estimated_arrival = NULL "
            "WHERE order_id = %s",
            (agreed_fee, order_id),
        )
    fee_en = "No fee was charged." if agreed_fee == 0 else f"A {agreed_fee} EGP fee will be charged."
    fee_ar = "بدون أي رسوم." if agreed_fee == 0 else f"سيتم خصم رسوم {agreed_fee} جنيه."
    return {"ok": True, "message": {"en": f"Order {order_id} has been cancelled. {fee_en}",
                                    "ar": f"تم إلغاء الطلب {order_id}. {fee_ar}"}}


# ---------------------------------------------------- change_destination

def _check_change(row, new_destination) -> dict:
    if row is None:
        return _not_found()
    status, oid = row["status"], row["order_id"]
    if status in NOT_CONFIRMED_YET:
        return _refuse("not_confirmed",
                       f"Order {oid} isn't confirmed yet. Please finish or edit it on the website.",
                       f"الطلب {oid} لم يتم تأكيده بعد. من فضلك أكمله أو عدله من الموقع.")
    if status not in CONFIRMED_NO_PICKUP:
        return _refuse("wrong_status",
                       f"The destination of order {oid} can't be changed any more.",
                       f"لم يعد من الممكن تغيير عنوان التوصيل للطلب {oid}.")
    if not row["in_window"]:
        return _refuse("window_closed",
                       f"Order {oid} was confirmed more than 15 minutes ago, so it can't be edited any more.",
                       f"تم تأكيد الطلب {oid} منذ أكثر من 15 دقيقة، لذلك لا يمكن تعديله.")

    place = find_place(new_destination)
    if place is None:
        names = ", ".join(p["address"] for p in PLACES.values())
        return _refuse("not_on_map",
                       f"Delivery to this destination is not available yet. Available places: {names}.",
                       f"التوصيل إلى هذه الوجهة غير متاح حتى الآن. الأماكن المتاحة: {names}.")
    address = PLACES[place]["address"]
    pickup_place = find_place(row["pickup_address"])
    if pickup_place == place:
        return _refuse("same_as_pickup",
                       "The new destination is the same as the pickup place.",
                       "عنوان التوصيل الجديد هو نفس عنوان الاستلام.")
    if find_place(row["destination_address"]) == place:
        return _refuse("same_destination",
                       f"Order {oid} is already going to {address}.",
                       f"الطلب {oid} متجه بالفعل إلى {address}.")

    km = get_route_distance_km(row["pickup_address"], address)
    priced = calculate_price(km, row["size_category"]) if km else {"ok": False}
    if not priced["ok"]:
        return _refuse("cannot_price",
                       "I can't calculate the price for this route. Please contact support.",
                       "لا أستطيع حساب السعر لهذا المسار. من فضلك تواصل مع الدعم.")
    old, new = float(row["price_egp"]), float(priced["price_egp"])
    return {
        "ok": True, "action": "change_destination", "order_id": oid,
        "destination": address, "distance_km": km, "old_price_egp": old, "new_price_egp": new,
        "message": {
            "en": (f"Change the destination of order {oid} from {row['destination_address']} to {address}? "
                   f"The route is {km} km, and the price changes from {old:g} EGP to {new:g} EGP. (yes / no)"),
            "ar": (f"هل تريد تغيير عنوان التوصيل للطلب {oid} من {row['destination_address']} إلى {address}؟ "
                   f"المسافة {km} كم، والسعر سيتغير من {old:g} جنيه إلى {new:g} جنيه. (نعم / لا)"),
        },
    }


def preview_change_destination(order_id, new_destination, user_id: int) -> dict:
    oid = _parse_order_id(order_id)
    if oid is None:
        return _not_found()
    with get_conn() as conn:
        return _check_change(_load(conn, oid, user_id, lock=False), new_destination)


def execute_change_destination(order_id: int, user_id: int, destination: str, agreed_price: float) -> dict:
    with get_conn() as conn:            # one transaction
        check = _check_change(_load(conn, order_id, user_id, lock=True), destination)
        if not check["ok"]:
            return check
        if check["new_price_egp"] != agreed_price:
            return {**check, "ok": False, "reason": "terms_changed"}
        conn.execute(
            "UPDATE orders SET destination_address = %s, price_egp = %s WHERE order_id = %s",
            (check["destination"], Decimal(str(agreed_price)), order_id),
        )
    return {"ok": True, "message": {
        "en": f"Done. Order {order_id} will now be delivered to {check['destination']}. New price: {agreed_price:g} EGP.",
        "ar": f"تم. سيتم توصيل الطلب {order_id} إلى {check['destination']}. السعر الجديد: {agreed_price:g} جنيه.",
    }}
