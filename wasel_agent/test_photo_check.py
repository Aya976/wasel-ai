"""test_photo_check.py : checks the photo rules and the real YOLO model.

HOW TO RUN (no database needed, the first run loads the model and takes a few seconds):
    cd wasel_agent
    python test_photo_check.py

The rules come from wasel_kb/docs/en/photo-validation.md: approved / unclear / rejected with 40% and 70%.
"""
import io
import sys
import traceback
from pathlib import Path

import numpy as np
from PIL import Image

import photo_check as pc

SAMPLES = Path(__file__).resolve().parent.parent / "wasel_web" / "samples"
SHARP, BRIGHT = 300.0, 120.0          # a good photo


def d(name, conf):
    return [{"name": name, "conf": conf}]


# ---------------------------------------------------------------- the rules (no model)

def test_nothing_detected_is_approved():
    v = pc.decide([], SHARP, BRIGHT)
    assert v["result"] == "approved" and v["reason"] is None


def test_a_normal_object_is_approved():
    assert pc.decide(d("book", 0.95) + d("cup", 0.9), SHARP, BRIGHT)["result"] == "approved"


def test_person_thresholds():
    assert pc.decide(d("person", 0.39), SHARP, BRIGHT)["result"] == "approved"
    assert pc.decide(d("person", 0.40), SHARP, BRIGHT) == {"result": "unclear", "reason": "person", "label": "person? 40%"}
    assert pc.decide(d("person", 0.69), SHARP, BRIGHT)["result"] == "unclear"
    assert pc.decide(d("person", 0.70), SHARP, BRIGHT)["result"] == "rejected"
    assert pc.decide(d("person", 0.99), SHARP, BRIGHT)["reason"] == "person"


def test_animals_knives_food_and_big_objects_have_their_own_reasons():
    assert pc.decide(d("dog", 0.9), SHARP, BRIGHT)["reason"] == "person"
    assert pc.decide(d("knife", 0.9), SHARP, BRIGHT)["reason"] == "prohibited"
    assert pc.decide(d("pizza", 0.9), SHARP, BRIGHT)["reason"] == "prohibited"
    assert pc.decide(d("bicycle", 0.9), SHARP, BRIGHT)["reason"] == "oversized"


def test_the_strongest_detection_decides():
    both = [{"name": "book", "conf": 0.99}, {"name": "person", "conf": 0.5}, {"name": "dog", "conf": 0.8}]
    v = pc.decide(both, SHARP, BRIGHT)
    assert v["result"] == "rejected" and v["label"] == "dog 80%"


def test_blurry_and_dark_are_unclear():
    assert pc.decide([], 5.0, BRIGHT) == {"result": "unclear", "reason": "blurry", "label": "too blurry"}
    assert pc.decide([], SHARP, 10.0) == {"result": "unclear", "reason": "dark", "label": "too dark"}


def test_a_rejection_beats_blur():
    assert pc.decide(d("person", 0.9), 5.0, 10.0)["result"] == "rejected"


# ---------------------------------------------------------------- the real model

def test_model_file_exists():
    assert pc.model_available(), f"missing {pc.MODEL_PATH}"


def test_sample_parcel_is_approved():
    v = pc.analyze((SAMPLES / "parcel-ok.jpg").read_bytes())
    assert v["result"] == "approved", v


def test_sample_blurry_is_unclear():
    v = pc.analyze((SAMPLES / "parcel-blurry.jpg").read_bytes())
    assert v["result"] == "unclear" and v["reason"] == "blurry", v


def test_sample_people_is_rejected():
    v = pc.analyze((SAMPLES / "parcel-person.jpg").read_bytes())
    assert v["result"] == "rejected" and v["reason"] == "person", v
    assert any(x["name"] == "person" for x in v["detections"])


def test_black_photo_is_unclear_dark():
    buf = io.BytesIO()
    Image.fromarray(np.zeros((300, 400, 3), np.uint8)).save(buf, "PNG")
    assert pc.analyze(buf.getvalue())["reason"] == "dark"


def test_tiny_photo_is_unclear():
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, "PNG")
    assert pc.analyze(buf.getvalue())["result"] == "unclear"


def test_png_and_webp_are_read_too():
    img = Image.open(SAMPLES / "parcel-ok.jpg")
    for fmt in ("PNG", "WEBP"):
        buf = io.BytesIO()
        img.save(buf, fmt)
        assert pc.analyze(buf.getvalue())["result"] == "approved", fmt


def test_garbage_is_refused():
    for raw in (b"", b"hello", b"\x89PNG\r\n\x1a\n" + b"0" * 50, b"<svg xmlns='http://www.w3.org/2000/svg'/>"):
        try:
            pc.analyze(raw)
        except pc.BadImage:
            continue
        raise AssertionError(f"accepted {raw[:12]!r}")


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("ok  ", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"\n{'All tests passed' if not failed else str(failed) + ' FAILED'} ({len(tests)})")
    sys.exit(1 if failed else 0)
