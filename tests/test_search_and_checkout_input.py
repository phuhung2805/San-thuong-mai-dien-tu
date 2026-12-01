"""Vietnamese accent-insensitive search and checkout input validation."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.textsearch import fold
from seed_data import seed

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def seeded_db():
    seed()


def names(q):
    res = client.get("/api/discovery/products", params={"q": q, "page": 1, "limit": 500})
    assert res.status_code == 200, res.text
    return {p["name"] for p in res.json()}


def test_fold_removes_vietnamese_accents_and_case():
    assert fold("ĐIỆN THOẠI Điện thoại") == "dien thoai dien thoai"
    assert fold("Áo sơ mi") == "ao so mi"


@pytest.mark.parametrize("variant", ["dien thoai", "ĐIỆN THOẠI", "Điện Thoại"])
def test_search_ignores_accents_and_case(variant):
    expected = names("điện thoại")
    assert expected
    assert names(variant) == expected


def test_suggestions_ignore_accents():
    res = client.get("/api/discovery/suggestions", params={"q": "dien thoai"})
    assert res.status_code == 200
    assert any(s["type"] == "product" for s in res.json())


def test_like_wildcards_in_keyword_are_literal():
    assert names("%") == set() or all("%" in n for n in names("%"))
    assert client.get("/api/discovery/products", params={"q": "'; DROP TABLE products; --"}).status_code == 200


def login(email):
    res = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}


@pytest.mark.parametrize("address,phone", [
    ("", "0912345678"),
    ("          ", "0912345678"),
    ("Hà Nội", "0912345678"),
    ("Số 1 Cầu Giấy, Hà Nội", "abc"),
    ("Số 1 Cầu Giấy, Hà Nội", "091234"),
    ("Số 1 Cầu Giấy, Hà Nội", "0112345678"),
])
def test_checkout_rejects_bad_address_or_phone(address, phone):
    product = client.get("/api/discovery/products", params={"in_stock": True, "page": 1, "limit": 1}).json()[0]
    res = client.post("/api/orders/checkout", headers=login("buyer@customer.vn"), json={
        "items": [{"product_id": product["id"], "quantity": 1}], "shipping_address": address, "phone": phone})
    assert res.status_code == 422, res.text


def test_checkout_accepts_spaced_phone():
    product = next(p for p in client.get("/api/discovery/products", params={"in_stock": True}).json() if not p["variants"])
    res = client.post("/api/orders/checkout", headers=login("buyer@customer.vn"), json={
        "items": [{"product_id": product["id"], "quantity": 1}], "shipping_address": "Số 1 Cầu Giấy, Hà Nội",
        "phone": "091 234 5678"})
    assert res.status_code == 200, res.text
