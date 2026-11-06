"""Storefront data behind the marketplace UI: discounts, deals, shop pages, schema upgrade."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.database import ensure_product_columns
from app.main import app
from seed_data import seed

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def seeded_db():
    seed()


def products(**params):
    res = client.get("/api/discovery/products", params={"page": 1, "limit": 500, **params})
    assert res.status_code == 200, res.text
    return res.json()


def test_discount_is_derived_from_list_price():
    discounted = [p for p in products() if p["discount_percent"] > 0]
    assert discounted
    for p in discounted:
        assert p["original_price"] > p["price"]
        assert p["discount_percent"] == round((1 - p["price"] / p["original_price"]) * 100)


def test_on_sale_returns_only_discounted_in_stock_products_biggest_first():
    deals = products(on_sale=True, sort_by="discount_desc")
    assert deals
    assert all(p["discount_percent"] > 0 and p["stock_quantity"] > 0 for p in deals)
    percents = [p["discount_percent"] for p in deals]
    assert percents == sorted(percents, reverse=True)


def test_shop_filter_and_public_profile():
    shop_id = products()[0]["shop_id"]
    listed = products(shop_id=shop_id)
    assert listed and all(p["shop_id"] == shop_id for p in listed)

    res = client.get(f"/api/discovery/shops/{shop_id}")
    assert res.status_code == 200
    profile = res.json()
    assert profile["product_count"] == len(listed)
    assert profile["total_sold"] == sum(p["sold_count"] for p in listed)
    assert client.get("/api/discovery/shops/999999").status_code == 404


@pytest.mark.parametrize("url", ["/api/discovery/shops/{shop}", "/api/products/{product}"])
def test_public_shop_data_hides_wallet_and_secret(url):
    p = products()[0]
    res = client.get(url.format(shop=p["shop_id"], product=p["id"]))
    assert res.status_code == 200
    body = res.json()
    shop = body.get("shop_info") or body
    assert shop.get("wallet_balance") is None
    assert "shop_secret" not in res.text


def test_product_card_shows_city_not_full_address():
    locations = {p["shop_location"] for p in products()}
    assert "Hà Nội" in locations
    assert "Thái Nguyên" in locations  # "Tỉnh Thái Nguyên"
    assert not any("Số " in loc for loc in locations)


def test_checkout_charges_sale_price_not_list_price():
    token = client.post("/api/auth/login", json={"email": "buyer@customer.vn", "password": "Password123!"}).json()["access_token"]
    client.cookies.clear()
    product = products(on_sale=True, sort_by="discount_desc")[0]
    res = client.post("/api/orders/checkout", json={
        "items": [{"product_id": product["id"], "quantity": 1}],
        "shipping_address": "Số 1 Cầu Giấy, Hà Nội", "phone": "0912345678",
        "buyer_latitude": 21.036, "buyer_longitude": 105.795, "payment_method": "WALLET_ESCROW",
    }, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200, res.text

    orders = client.get("/api/buyer/orders", headers={"Authorization": f"Bearer {token}"}).json()
    item = next(o for o in orders if o["id"] == res.json()["orders"][0]["order_id"])["items"][0]
    assert item["unit_price"] == product["price"]
    assert item["image"]


def test_existing_database_is_upgraded_once(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, price FLOAT)"))
        c.execute(text("INSERT INTO products (id, price) VALUES (1, 90000), (5, 90000)"))

    ensure_product_columns(engine)
    assert "original_price" in {col["name"] for col in inspect(engine).get_columns("products")}
    with engine.begin() as c:
        assert c.execute(text("SELECT original_price FROM products WHERE id = 1")).scalar() == 100000
        assert c.execute(text("SELECT original_price FROM products WHERE id = 5")).scalar() is None
        c.execute(text("UPDATE products SET original_price = 777 WHERE id = 5"))

    ensure_product_columns(engine)  # A second start must not overwrite anything.
    with engine.begin() as c:
        assert c.execute(text("SELECT original_price FROM products WHERE id = 5")).scalar() == 777


def test_cart_quote_matches_what_checkout_charges_and_is_capped():
    token = client.post("/api/auth/login", json={"email": "buyer@customer.vn", "password": "Password123!"}).json()["access_token"]
    client.cookies.clear()
    all_products = products()
    far_shop_products = {p["shop_id"]: p for p in all_products}
    product_ids = [p["id"] for p in far_shop_products.values()][:5]
    where = {"buyer_latitude": 21.036, "buyer_longitude": 105.795}

    quote = client.post("/api/orders/shipping-quote", json={"product_ids": product_ids, **where})
    assert quote.status_code == 200
    quotes = {q["shop_id"]: q["shipping_fee"] for q in quote.json()}
    assert all(15000 <= fee <= 50000 for fee in quotes.values())
    assert max(quotes.values()) == 50000  # Shops far from Hanoi hit the cap.

    res = client.post("/api/orders/checkout", json={
        "items": [{"product_id": pid, "quantity": 1} for pid in product_ids],
        "shipping_address": "Số 1 Cầu Giấy, Hà Nội", "phone": "0912345678",
        "payment_method": "WALLET_ESCROW", **where,
    }, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200, res.text
    for order in res.json()["orders"]:
        assert order["shipping_fee"] == quotes[order["shop_id"]]
