"""pricing_tools.py : the chatbot's calculator for delivery prices.

WHAT IS IN HERE?
One tool (a plain Python function):
    calculate_price(distance_km, ...)  -> the price, with a breakdown

WHY CODE AND NOT THE AI?
Language models are bad at arithmetic. The price must be exactly right, so the
chatbot never calculates it itself. It calls this function and repeats the answer.

THE RULES (copied from wasel_kb/docs/en/pricing.md and package-rules.md):
    price = 50 EGP start fee + distance fee + size fee
    - Distance fee: each distance band has its own price per km, and a band's
      price applies ONLY to the km that fall inside that band.
    - Size fee: small +0, medium +15, large +30. A package is charged as the
      smallest size it fits into. Weight never changes the price.
    - Limits: at most 30 x 30 x 30 cm and 3 kg (including the packaging).
    - No extra fee for fragile items, express delivery or insurance.
    If you change a number in the docs, change it here too (and in the tests).

HOW TO TEST IT?
From the "wasel_agent" folder (no database needed):
    python test_pricing_tools.py
"""
import math

START_FEE = 50

# (upper end of the band in km, EGP per km). The last band has no upper end.
# 0-10 km: 8 | 10-15 km: 15 | 15-20 km: 7 | 20-25 km: 9 | 25-30 km: 10 | over 30 km: 7
DISTANCE_BANDS = [(10, 8), (15, 15), (20, 7), (25, 9), (30, 10), (math.inf, 7)]

# size name -> (biggest side in cm, extra fee in EGP)
SIZES = {"small": (15, 0), "medium": (25, 15), "large": (30, 30)}

MAX_SIDE_CM = 30
MAX_WEIGHT_KG = 3

FIRST_ORDER_DISCOUNT = 0.5  # "50% off the first trip" (pricing.md)


def _number(value) -> float | None:
    """Turn the input into a normal positive number, or None if it is not usable."""
    if isinstance(value, bool):          # True/False are not numbers here
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number) or number <= 0:
        return None
    return number


def _distance_fee(distance_km: float) -> float:
    """Add up the fee band by band."""
    fee = 0.0
    band_start = 0
    for band_end, price_per_km in DISTANCE_BANDS:
        if distance_km <= band_start:
            break
        km_in_band = min(distance_km, band_end) - band_start
        fee += km_in_band * price_per_km
        band_start = band_end
    return fee


def _size_from_dimensions(length_cm, width_cm, height_cm) -> str | None:
    """The smallest size category the package fits into (None if it is too big or invalid)."""
    sides = [_number(length_cm), _number(width_cm), _number(height_cm)]
    if None in sides:
        return None
    biggest = max(sides)
    for name, (limit, _fee) in SIZES.items():   # small, medium, large (smallest first)
        if biggest <= limit:
            return name
    return None


def _error(reason: str, message: str) -> dict:
    return {"ok": False, "reason": reason, "message": message}


def calculate_price(
    distance_km,
    size_category: str | None = None,
    length_cm=None,
    width_cm=None,
    height_cm=None,
    weight_kg=None,
    first_order: bool = False,
) -> dict:
    """Calculate the delivery price.

    Give the size in ONE of two ways:
        size_category="small" | "medium" | "large"
        or length_cm, width_cm, height_cm (we pick the smallest size that fits)
    weight_kg is optional. If given, it is only checked against the 3 kg limit.
    first_order=True applies the 50% first-trip discount to the whole price.
    (Assumption: pricing.md does not say what the 50% applies to. We apply it to the total.)

    Returns {"ok": True, "price_egp": ..., "breakdown": {...}}
    or      {"ok": False, "reason": "...", "message": "..."}  when the input is not valid.
    """
    distance = _number(distance_km)
    if distance is None:
        return _error("invalid_distance", "The distance must be a number of km greater than 0.")

    # --- work out the size ---
    if size_category is not None:
        size = str(size_category).strip().lower()
        if size not in SIZES:
            return _error("invalid_size", "The size must be small, medium or large.")
    elif None not in (length_cm, width_cm, height_cm):
        size = _size_from_dimensions(length_cm, width_cm, height_cm)
        if size is None:
            sides = [_number(length_cm), _number(width_cm), _number(height_cm)]
            if None in sides:
                return _error("invalid_size", "The package dimensions must be numbers greater than 0.")
            return _error(
                "too_large",
                f"The package is too big. The maximum is {MAX_SIDE_CM} x {MAX_SIDE_CM} x {MAX_SIDE_CM} cm.",
            )
    else:
        return _error("missing_size", "Please give the size category or the length, width and height.")

    # --- weight (never changes the price, only has to be within the limit) ---
    if weight_kg is not None:
        weight = _number(weight_kg)
        if weight is None:
            return _error("invalid_weight", "The weight must be a number of kg greater than 0.")
        if weight > MAX_WEIGHT_KG:
            return _error("too_heavy", f"The package is too heavy. The maximum is {MAX_WEIGHT_KG} kg.")

    distance_fee = round(_distance_fee(distance), 2)
    size_fee = SIZES[size][1]
    subtotal = START_FEE + distance_fee + size_fee
    discount = round(subtotal * FIRST_ORDER_DISCOUNT, 2) if first_order else 0
    total = round(subtotal - discount, 2)

    return {
        "ok": True,
        "price_egp": total,
        "breakdown": {
            "start_fee": START_FEE,
            "distance_km": distance,
            "distance_fee": distance_fee,
            "size_category": size,
            "size_fee": size_fee,
            "first_order_discount": discount,
        },
    }
