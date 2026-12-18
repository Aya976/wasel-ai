"""photo_check.py : the photo check. A YOLO object-detection model looks at the photo of the item.

THE RULES (from wasel_kb/docs/en/photo-validation.md)
  approved : nothing prohibited, no person and no oversized object is found with a confidence of 40% or more.
             Finding nothing at all is fine: a normal item that YOLO does not know is still a valid package.
  rejected : a prohibited item, a person or an animal, or an oversized object is found with 70% or more.
  unclear  : the photo is too blurry or too dark, OR such an object is found with 40% to 70%.
             The sender may retake the photo up to 3 times, then an admin looks at it.
The two numbers (40% and 70%) are the constants below. The document says they will be tuned during testing.

WHAT YOLO CAN SEE
  yolov8n is trained on the 80 everyday object types of the COCO data set. It knows people, animals, knives,
  vehicles, furniture and some foods. It does NOT know cash, drugs, aerosols or perfume: those cannot be found
  by this model (the sender's declaration, the weight check at pickup and the receiver's check cover them).
  The groups below say which of the 80 types count as which rule.

HOW TO RUN IT ON ITS OWN
    python photo_check.py some_photo.jpg
"""
import io
import os
import sys
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
MODEL_PATH = os.getenv("WASEL_YOLO_MODEL", str(HERE / "models" / "yolov8n.pt"))

REJECT_AT = 0.70          # a prohibited detection at or above this: rejected
UNCLEAR_AT = 0.40         # a prohibited detection at or above this (and below REJECT_AT): unclear
BLUR_BELOW = 40.0         # sharpness (variance of the Laplacian) under this: too blurry
DARK_BELOW = 35.0         # average brightness (0-255) under this: too dark
MIN_SIDE = 96             # a photo smaller than this (pixels) is not usable
MAX_SIDE_PIXELS = 6000    # refuse absurdly large images (decompression bomb protection)

# which detected object types break which rule (names are the COCO class names)
PEOPLE_AND_ANIMALS = {"person", "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe"}
WEAPONS = {"knife"}
PERISHABLE_FOOD = {"banana", "apple", "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake"}
OVERSIZED = {"bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "bench", "chair", "couch",
             "bed", "dining table", "toilet", "refrigerator", "oven", "microwave", "surfboard", "skis", "snowboard"}

# the reason code shown to the sender (same codes as the admin's reject reasons)
REASON_OF = {**{n: "person" for n in PEOPLE_AND_ANIMALS}, **{n: "prohibited" for n in WEAPONS | PERISHABLE_FOOD},
             **{n: "oversized" for n in OVERSIZED}}

_model = None
_lock = threading.Lock()


def _get_model():
    """Load the YOLO model once (it takes a second or two) and keep it."""
    global _model
    with _lock:
        if _model is None:
            from ultralytics import YOLO          # imported late so the rest of the API starts fast
            _model = YOLO(MODEL_PATH)
        return _model


def model_available() -> bool:
    return Path(MODEL_PATH).is_file()


# ------------------------------------------------------------------ the rules (no model needed, easy to test)

def decide(detections: list[dict], sharpness: float, brightness: float) -> dict:
    """detections = [{"name": "person", "conf": 0.91}, ...]. Returns {result, reason, label}.

    result is approved, unclear or rejected. reason is None, person, prohibited, oversized, blurry or dark.
    """
    risky = sorted((d for d in detections if d["name"] in REASON_OF), key=lambda d: -d["conf"])
    if risky and risky[0]["conf"] >= REJECT_AT:
        top = risky[0]
        return {"result": "rejected", "reason": REASON_OF[top["name"]], "label": f"{top['name']} {round(top['conf'] * 100)}%"}
    if risky and risky[0]["conf"] >= UNCLEAR_AT:
        top = risky[0]
        return {"result": "unclear", "reason": REASON_OF[top["name"]], "label": f"{top['name']}? {round(top['conf'] * 100)}%"}
    if brightness < DARK_BELOW:
        return {"result": "unclear", "reason": "dark", "label": "too dark"}
    if sharpness < BLUR_BELOW:
        return {"result": "unclear", "reason": "blurry", "label": "too blurry"}
    seen = max(detections, key=lambda d: d["conf"]) if detections else None
    label = f"{seen['name']} {round(seen['conf'] * 100)}%" if seen else "no prohibited item"
    return {"result": "approved", "reason": None, "label": label}


def _sharpness(gray: np.ndarray) -> float:
    """Variance of the Laplacian: high for a sharp photo, low for a blurry one."""
    import cv2
    h, w = gray.shape
    k = 512 / max(h, w)
    if k < 1:                                   # always measure at about the same size
        gray = cv2.resize(gray, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


class BadImage(ValueError):
    """The bytes are not an image we can read."""


def open_image(raw: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception as error:
        raise BadImage("not a readable image") from error
    if img.width > MAX_SIDE_PIXELS or img.height > MAX_SIDE_PIXELS:
        raise BadImage("image is too large")
    return ImageOps.exif_transpose(img).convert("RGB")      # phones store the rotation in EXIF


def analyze(raw: bytes) -> dict:
    """Check one photo (the bytes of a PNG, JPEG, WebP or GIF). Never stores it.

    Returns {result, reason, label, detections}. Raises BadImage if the bytes are not an image.
    """
    img = open_image(raw)
    if min(img.size) < MIN_SIDE:
        return {"result": "unclear", "reason": "blurry", "label": "photo too small", "detections": []}
    arr = np.asarray(img)
    gray = arr.mean(axis=2).astype(np.uint8)
    sharp, bright = _sharpness(gray), float(gray.mean())
    model = _get_model()
    out = model.predict(arr[:, :, ::-1], conf=0.25, verbose=False)[0]        # YOLO expects BGR
    detections = [{"name": model.names[int(c)], "conf": round(float(p), 3)} for c, p in zip(out.boxes.cls, out.boxes.conf)]
    verdict = decide(detections, sharp, bright)
    verdict["detections"] = detections
    verdict["sharpness"], verdict["brightness"] = round(sharp, 1), round(bright, 1)
    return verdict


if __name__ == "__main__":
    for path in sys.argv[1:] or []:
        v = analyze(Path(path).read_bytes())
        print(f"{path}: {v['result']} ({v['reason']}) {v['label']} | sharp {v['sharpness']} bright {v['brightness']} | {v['detections']}")
