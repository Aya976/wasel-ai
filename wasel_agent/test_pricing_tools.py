"""test_pricing_tools.py : checks that calculate_price follows the pricing docs.

HOW TO RUN (no database needed):
    cd wasel_agent
    python test_pricing_tools.py

The expected numbers below are worked out by hand from pricing.md.
"""
from pricing_tools import calculate_price


def price(*args, **kwargs):
    result = calculate_price(*args, **kwargs)
    assert result["ok"] is True, result
    return result["price_egp"]


def test_doc_example_small_12km():
    # pricing.md: 50 + (10 x 8) + (2 x 15) = 160
    assert price(12, "small") == 160


def test_doc_example_medium_12km():
    # pricing.md: the same trip with a medium package costs 175
    assert price(12, "medium") == 175


def test_large_adds_30():
    assert price(12, "large") == 190


def test_inside_first_band():
    assert price(5, "small") == 90          # 50 + 5 x 8


def test_band_edges():
    assert price(10, "small") == 130        # 50 + 80
    assert price(15, "small") == 205        # 130 + 5 x 15
    assert price(20, "small") == 240        # 205 + 5 x 7
    assert price(25, "small") == 285        # 240 + 5 x 9
    assert price(30, "small") == 335        # 285 + 5 x 10


def test_over_30km():
    assert price(35, "small") == 370        # 335 + 5 x 7


def test_20km_question_from_the_eval_set():
    assert price(20, "small") == 240


def test_fractional_km():
    assert price(12.5, "small") == 167.5    # 50 + 80 + 2.5 x 15


def test_weight_does_not_change_price():
    assert price(12, "small", weight_kg=0.5) == price(12, "small", weight_kg=3) == 160


def test_size_from_dimensions():
    assert calculate_price(12, length_cm=10, width_cm=10, height_cm=10)["breakdown"]["size_category"] == "small"
    assert calculate_price(12, length_cm=15, width_cm=15, height_cm=15)["breakdown"]["size_category"] == "small"
    assert calculate_price(12, length_cm=16, width_cm=10, height_cm=10)["breakdown"]["size_category"] == "medium"
    assert calculate_price(12, length_cm=25, width_cm=25, height_cm=25)["breakdown"]["size_category"] == "medium"
    assert calculate_price(12, length_cm=30, width_cm=30, height_cm=30)["breakdown"]["size_category"] == "large"
    assert price(12, length_cm=20, width_cm=10, height_cm=10) == 175


def test_too_big():
    result = calculate_price(12, length_cm=40, width_cm=10, height_cm=10)
    assert result["ok"] is False and result["reason"] == "too_large"


def test_too_heavy():
    result = calculate_price(12, "small", weight_kg=3.5)
    assert result["ok"] is False and result["reason"] == "too_heavy"


def test_first_order_discount():
    assert price(12, "small", first_order=True) == 80      # 160 / 2
    assert price(12, "small") == 160                       # off by default


def test_messy_size_text():
    assert price(12, "  Medium ") == 175


def test_missing_or_invalid_input_never_crashes():
    cases = [
        (calculate_price(None, "small"), "invalid_distance"),
        (calculate_price("abc", "small"), "invalid_distance"),
        (calculate_price(0, "small"), "invalid_distance"),
        (calculate_price(-5, "small"), "invalid_distance"),
        (calculate_price(float("nan"), "small"), "invalid_distance"),
        (calculate_price(float("inf"), "small"), "invalid_distance"),
        (calculate_price(True, "small"), "invalid_distance"),
        (calculate_price(12), "missing_size"),
        (calculate_price(12, "huge"), "invalid_size"),
        (calculate_price(12, length_cm=10, width_cm=10), "missing_size"),
        (calculate_price(12, length_cm="x", width_cm=10, height_cm=10), "invalid_size"),
        (calculate_price(12, "small", weight_kg="heavy"), "invalid_weight"),
        (calculate_price(12, "small", weight_kg=0), "invalid_weight"),
    ]
    for result, reason in cases:
        assert result["ok"] is False and result["reason"] == reason, (result, reason)


def test_numbers_as_text_are_understood():
    assert price("12", "small") == 160


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"\nAll tests passed ({len(tests)}).")
