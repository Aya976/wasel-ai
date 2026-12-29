"""test_products.py : tests for the products and the text + photo search.

Run from the wasel_agent folder (Docker database, Ollama with bge-m3, and the CLIP model):
    python test_products.py

The test pictures are simple drawings. The products it creates are removed at the end.
"""
import base64
import io
import sys
import traceback

from PIL import Image, ImageDraw

from test_helpers import reset_window_orders  # noqa: F401  (imports first: it adds wasel_db to the path)
from db import get_conn

from fastapi.testclient import TestClient

import api
import auth
import products

client = TestClient(api.app)
made: list[int] = []


def drawing(kind: str, size: int = 320, shade: int = 0) -> bytes:
    """A very simple picture of a thing, so the tests need no photo files."""
    im = Image.new("RGB", (320, 320), (235, 235, 230))
    d = ImageDraw.Draw(im)
    if kind == "chair":
        d.rectangle([95, 40, 215, 170], fill=(200 - shade, 30, 30))
        d.rectangle([80, 170, 240, 200], fill=(30, 30, 30))
        d.line([160, 200, 160, 260], fill=(60, 60, 60), width=14)
        d.line([90, 290, 160, 255, 230, 290], fill=(30, 30, 30), width=12)
    else:                                                    # a bicycle
        for x in (80, 240):
            d.ellipse([x - 55, 170, x + 55, 280], outline=(20, 60, 160 - shade), width=10)
        d.line([80, 225, 140, 140, 215, 140, 160, 225, 80, 225], fill=(20, 60, 160 - shade), width=9)
        d.line([140, 140, 160, 225], fill=(20, 60, 160), width=9)
        d.line([215, 140, 240, 225], fill=(20, 60, 160), width=9)
        d.line([215, 140, 205, 105, 235, 105], fill=(20, 20, 20), width=9)
    out = io.BytesIO()
    im.resize((size, size)).save(out, "JPEG", quality=80)
    return out.getvalue()


def url(raw: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode()


def as_user(uid: int = 1) -> dict:
    return {"Cookie": f"{auth.COOKIE_NAME}={auth.create_session(uid)}"}


def post(headers=None, **changes):
    body = {"type": "furniture", "name": "gaming chair", "image": url(drawing("chair")),
            "description": "A red gaming chair with a high back. It has wheels and is very comfortable.", "price": 3500}
    body.update(changes)
    r = client.post("/api/products", headers=as_user() if headers is None else headers, json=body)
    if r.status_code == 201:
        made.append(r.json()["id"])
    client.cookies.clear()
    return r


def names(found) -> list[str]:
    return [p["name"] for p in found if p["id"] in made]


def test_selling_needs_a_login():
    assert post(headers={}).status_code == 401


def test_all_four_things_are_required():
    for field in ("type", "name", "description", "image"):
        assert post(**{field: ""}).status_code == 422, field
    assert post(image="data:image/jpeg;base64,aGVsbG8=").status_code == 422


def test_description_needs_two_sentences():
    r = post(description="Only one sentence about this chair.")
    assert r.status_code == 422 and r.json()["detail"]["reason"] == "bad_description"
    assert products.count_sentences("كرسي ألعاب مريح. لونه أحمر وله عجلات.") == 2
    assert products.count_sentences("Price 1.5 thousand pounds") == 1


def test_price_is_required_and_positive():
    for bad in (0, -5, "", "abc"):
        assert post(price=bad).status_code == 422, bad


def test_seller_adds_and_buyer_sees():
    assert post().status_code == 201
    assert post(type="sports", name="road bicycle", image=url(drawing("bicycle")),
                description="A blue road bicycle for adults. The tyres are new and the frame is light.").status_code == 201
    listed = client.get("/api/products").json()["products"]
    chair = next(p for p in listed if p["id"] == made[0])
    assert set(chair) == {"id", "type", "name", "description", "price_egp", "image_url"}
    assert chair["price_egp"] == 3500
    picture = client.get(chair["image_url"])
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/jpeg"


def test_products_can_only_be_viewed():
    for method in (client.delete, client.put, client.patch):
        assert method(f"/api/products/{made[0]}").status_code in (404, 405)


def test_search_by_text():
    assert names(products.search_products("I am looking for a comfortable chair for gaming"))[0] == "gaming chair"
    assert names(products.search_products("عايز عجلة"))[:1] in ([], ["road bicycle"])
    assert products.search_products("I want a washing machine") == []


def test_shopping_messages_are_recognised():
    for text in ("do you have a bicycle for sale?", "I am looking for a gaming chair", "عندكم عجلة للبيع؟", "what products are available?",
                 "i want a playstation", "عايز حاجة ألعب عليها فيفا"):
        assert products.is_shopping(text), text
    for text in ("Can I send a chair?", "I am looking for my order", "What are your working hours?", "ينفع أبعت منتج؟", "I want a refund", "I need help with my account", "عايز أعرف مواعيد العمل"):
        assert not products.is_shopping(text), text
    assert products.asks_for_everything("what products are available?") and not products.asks_for_everything("a chair for sale")
    assert set(made) <= {p["id"] for p in products.list_products()}


def test_search_by_photo():
    assert names(products.search_products(image=drawing("chair", size=260, shade=30))) == ["gaming chair"]
    plain = io.BytesIO()
    Image.effect_noise((320, 320), 90).convert("RGB").save(plain, "JPEG")
    assert products.search_products(image=plain.getvalue()) == []


def test_search_by_text_and_photo():
    assert names(products.search_products("a bicycle like this", drawing("bicycle", shade=40))) == ["road bicycle"]


def test_chat_with_a_photo():
    r = client.post("/chat", json={"image": url(drawing("chair", size=280)), "session_id": "t-photo"})
    assert r.status_code == 200, r.text
    assert "gaming chair" in r.json()["reply"] and "gaming chair" in [p["name"] for p in r.json()["products"]]
    assert client.post("/chat", json={"message": ""}).status_code == 422


if __name__ == "__main__":
    products.ensure_table()
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    failed = 0
    try:
        for test in tests:
            try:
                test()
                print(f"ok    {test.__name__}")
            except Exception:
                failed += 1
                print(f"FAIL  {test.__name__}")
                traceback.print_exc(limit=2)
    finally:
        with get_conn() as conn:
            conn.execute("DELETE FROM products WHERE product_id = ANY(%s)", (made,))
            conn.execute("DELETE FROM sessions")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
