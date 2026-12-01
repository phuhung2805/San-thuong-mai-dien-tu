from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from threading import Barrier

import pyotp
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.database import Base, ensure_columns, get_db
from app.main import app
from app.models import (
    Category, EscrowWallet, Order, OrderStatus, Package, PackageStatus, Product, ProductVariant,
    Shop, User, UserRole, Voucher, VoucherUsage, WalletTransaction,
)
from app.modules.auth.router import FAILED_LOGIN_ATTEMPTS
from app.security import create_access_token, hash_password

PASSWORD = "Local-test-password!"
CHECKOUT = {"shipping_address": "12 Tràng Tiền, Hà Nội", "phone": "0901234567", "payment_method": "COD"}
PRICE = 100_000


@pytest.fixture(scope="module")
def password_hash():
    return hash_password(PASSWORD)


@pytest.fixture
def mart(tmp_path, password_hash, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'mart.db').as_posix()}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)
    with session.begin() as db:
        for number, role in enumerate([UserRole.BUYER, UserRole.BUYER, UserRole.SHOP, UserRole.SHOP, UserRole.ADMIN, UserRole.SHIPPER], 1):
            db.add(User(id=number, email=f"module-{number}@example.com", full_name=role,
                        password_hash=password_hash, role=role))
        db.add_all([
            Shop(id=1, owner_id=3, shop_name="Gian hàng A", address="Hà Nội", shop_secret="a"),
            Shop(id=2, owner_id=4, shop_name="Gian hàng B", address="Hà Nội", shop_secret="b"),
            Category(id=1, name="Điện thoại & Phụ kiện"),
            Category(id=2, name="Ốp lưng", parent_id=1),
            Category(id=3, name="Điện thoại", parent_id=1),
            Category(id=4, name="Sách"),
            Product(id=1, shop_id=1, name="Ốp điện thoại", category="Điện thoại & Phụ kiện",
                    category_id=2, price=PRICE, stock_quantity=20, rating=4.8),
            Product(id=2, shop_id=2, name="Điện thoại", category="Điện thoại & Phụ kiện",
                    category_id=3, price=300_000, stock_quantity=20, rating=3.8),
            Product(id=3, shop_id=1, name="Sách", category="Sách",
                    category_id=4, price=20_000, stock_quantity=0, rating=4.9),
        ])

    def dependency():
        with session() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, dependency)
    monkeypatch.setattr("app.uploads.UPLOAD_DIR", tmp_path)
    monkeypatch.setattr("app.modules.review.service.UPLOAD_DIR", tmp_path)
    FAILED_LOGIN_ATTEMPTS.clear()
    yield TestClient(app), session
    FAILED_LOGIN_ATTEMPTS.clear()
    engine.dispose()


def headers(user=1, token=None):
    return {"Authorization": "Bearer " + (token or create_access_token({"sub": str(user), "tv": 0}))}


def line(product, quantity=1, **extras):
    return {"product_id": product, "quantity": quantity, **extras}


def checkout(client, items, user=1, **extras):
    return client.post("/api/orders/checkout", headers=headers(user), json={**CHECKOUT, "items": items, **extras})


def voucher_terms(code, **extras):
    now = datetime.utcnow()
    return {
        "code": code, "type": "FIXED", "value": 20_000,
        "starts_at": (now - timedelta(days=1)).isoformat(), "ends_at": (now + timedelta(days=1)).isoformat(),
        **extras,
    }


def create_voucher(client, code, user=5, **extras):
    result = client.post("/api/vouchers/manage", json=voucher_terms(code, **extras), headers=headers(user))
    assert result.status_code == 200, result.text
    return result.json()


@pytest.mark.parametrize("user_id", [1, 3, 5, 6])
def test_totp_setup_login_disable_and_revocation(mart, user_id):
    client, _ = mart
    credentials = {"email": f"module-{user_id}@example.com", "password": PASSWORD}
    login = client.post("/api/auth/login", json=credentials)
    old = login.json()["access_token"]
    setup = client.post("/api/auth/2fa/setup", headers=headers(token=old)).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    assert setup["qr_image"].startswith("data:image/png;base64,")
    code = pyotp.TOTP(setup["secret"]).at(datetime.now() + timedelta(seconds=30))
    enabled = client.post("/api/auth/2fa/confirm", json={"code": code}, headers=headers(token=old))
    assert enabled.status_code == 200, enabled.text
    assert client.get("/api/auth/me", headers=headers(token=old)).status_code == 401
    assert client.get("/api/auth/me", headers=headers(token=enabled.json()["access_token"])).json()["totp_enabled"]
    client.cookies.clear()
    challenge = client.post("/api/auth/login", json=credentials)
    assert set(challenge.json()) == {"otp_required", "otp_token"}
    assert "access_token" not in challenge.cookies
    token = challenge.json()["otp_token"]
    assert client.get("/api/auth/me", headers=headers(token=token)).status_code == 401
    assert client.post("/api/auth/login/otp", json={"otp_token": token, "code": "x"}).status_code == 422
    completed = client.post("/api/auth/login/otp", json={"otp_token": token, "code": code})
    assert completed.status_code == 200, completed.text
    assert client.post("/api/auth/login/otp", json={"otp_token": token, "code": code}).status_code == 429
    session = headers(token=completed.json()["access_token"])
    assert client.post("/api/auth/2fa/disable", json={"code": code, "password": "wrong"}, headers=session).status_code == 400
    assert client.post("/api/auth/2fa/disable", json={"code": code, "password": PASSWORD}, headers=session).status_code == 200
    assert client.get("/api/auth/me", headers=session).status_code == 401
    assert "access_token" in client.post("/api/auth/login", json=credentials).json()


def test_totp_challenge_has_five_attempts(mart):
    client, session = mart
    secret = pyotp.random_base32()
    with session.begin() as db:
        db.get(User, 1).totp_secret = secret
    otp = pyotp.TOTP(secret)
    now = datetime.now()
    valid = {otp.at(now + timedelta(seconds=30 * i)) for i in (-2, -1, 0, 1, 2)}
    wrong = next(f"{i:06d}" for i in range(10) if f"{i:06d}" not in valid)
    result = client.post("/api/auth/login", json={"email": "module-1@example.com", "password": PASSWORD})
    token = result.json()["otp_token"]
    for _ in range(5):
        assert client.post("/api/auth/login/otp", json={"otp_token": token, "code": wrong}).status_code == 401
    throttled = client.post("/api/auth/login/otp", json={"otp_token": token, "code": otp.now()})
    assert throttled.status_code == 429 and "mã xác thực" in throttled.json()["detail"]
    # Clear the IP throttle to verify the per-challenge database limit independently.
    FAILED_LOGIN_ATTEMPTS.clear()
    assert client.post("/api/auth/login/otp", json={"otp_token": token, "code": otp.now()}).status_code == 429


def test_category_tree_and_filters(mart):
    client, _ = mart
    tree = client.get("/api/discovery/category-tree").json()
    assert {child["id"] for parent in tree if parent["id"] == 1 for child in parent["children"]} == {2, 3}

    def ids(**params):
        response = client.get("/api/discovery/products", params=params)
        assert response.status_code == 200, response.text
        return [item["id"] for item in response.json()]

    assert ids(category_id=1, sort_by="newest") == [2, 1]
    assert ids(category_id=2) == [1]
    assert ids(category="Ốp lưng") == [1]
    assert ids(category_id=1, min_rating=4, shop_id=1, min_price=50_000, max_price=200_000) == [1]
    assert ids(in_stock=True) == [1, 2]
    assert set(client.get("/api/discovery/categories").json()) == {"Sách", "Điện thoại & Phụ kiện"}


def race_checkout(client, items, **vouchers):
    barrier = Barrier(2)

    def worker(buyer):
        barrier.wait()
        return checkout(client, items, user=buyer, **vouchers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(worker, [1, 2]))


def test_variant_inventory_snapshot_and_cancel(mart):
    client, session = mart
    path = "/api/shop/products/1/variants"
    data = {"name": "Đen / M", "sku": "BLACK-M", "price": 115_000, "stock": 1}
    assert client.post(path, headers=headers(4), json=data).status_code == 404
    result = client.post(path, headers=headers(3), json=data)
    assert result.status_code == 200, result.text
    variant = result.json()
    assert client.post(path, headers=headers(3), json=data).status_code == 409
    assert checkout(client, [line(1)]).status_code == 400
    assert checkout(client, [line(2, variant_id=variant["id"])]).status_code == 400
    chosen = line(1, variant_id=variant["id"], price=1)
    assert checkout(client, [chosen, chosen]).status_code == 400
    results = race_checkout(client, [chosen])
    assert sorted(result.status_code for result in results) == [200, 400]
    index = next(i for i, result in enumerate(results) if result.status_code == 200)
    order = results[index].json()["orders"][0]
    order_id = order["order_id"]
    assert order["subtotal"] == 115_000
    assert client.get("/api/discovery/products?category_id=2&in_stock=true").json() == []
    assert client.put(f"{path}/{variant['id']}", headers=headers(3),
                      json={**data, "expected_stock": 1}).status_code == 409
    updated = client.put(f"{path}/{variant['id']}", headers=headers(3), json={**data, "stock": 0, "name": "Màu đen"})
    assert updated.status_code == 200
    item = client.get(f"/api/orders/{order_id}", headers=headers(index + 1)).json()["items"][0]
    assert item["variant_name"] == "Đen / M"
    for _ in range(2):
        assert client.post(f"/api/orders/{order_id}/cancel", headers=headers(index + 1),
                           json={"reason": "Hủy đơn thử nghiệm"}).status_code == 200
    with session() as db:
        assert db.get(ProductVariant, variant["id"]).stock == 1
        assert db.get(Product, 1).stock_quantity == 20


def test_voucher_management_preview_and_validation(mart):
    client, _ = mart
    expired = create_voucher(client, "EXPIRED", starts_at="2020-01-01", ends_at="2021-01-01")
    create_voucher(client, "MINIMUM", min_order_value=200_000)
    shop = create_voucher(client, "SHOPMAX", user=3, type="PERCENT", value=50, max_discount=10_000)
    assert shop["scope"] == "SHOP" and shop["shop_id"] == 1
    assert client.put(f"/api/vouchers/manage/{shop['id']}", json=voucher_terms("SHOPMAX"), headers=headers(4)).status_code == 404
    assert client.get("/api/vouchers/manage", headers=headers(1)).status_code == 403
    assert client.put(f"/api/vouchers/manage/{expired['id']}", json=voucher_terms("EXPIRED", active=False),
                      headers=headers(5)).json()["active"] is False
    create_voucher(client, "PAST", starts_at="2020-01-01", ends_at="2021-01-01")
    preview = "/api/vouchers/preview"
    for payload, reason in [
        ({"platform_voucher": "PAST"}, "hết hạn"),
        ({"platform_voucher": "MINIMUM"}, "tối thiểu"),
        ({"shop_vouchers": {"2": "SHOPMAX"}}, "không thuộc"),
    ]:
        response = client.post(preview, headers=headers(), json={"items": [line(1), line(2)] if "shop_vouchers" in payload else [line(1)], **payload})
        assert response.status_code == 400 and reason in response.json()["detail"]
    available = client.get("/api/vouchers", headers=headers(), params={"items": '[{"product_id":1,"quantity":1}]'})
    assert available.json() == [{"code": "SHOPMAX", "scope": "SHOP", "shop_id": 1, "discount": 10_000}]
    assert client.post(preview, headers=headers(), json={"items": [line(1)], "shop_vouchers": {"1": "SHOPMAX"}}).json()["shop_discount"] == 10_000


def test_voucher_split_payout_and_partial_cancellation(mart):
    client, session = mart
    platform = create_voucher(client, "PLATFORM", value=31_201, usage_limit=2)
    first = create_voucher(client, "SHOP1", user=3)
    basket = [line(1), line(2)]
    params = {"platform_voucher": "PLATFORM", "shop_vouchers": {"1": "SHOP1"}}
    preview = client.post("/api/vouchers/preview", headers=headers(), json={"items": basket, **params}).json()
    assert preview["platform_discounts"] == {"1": 6569, "2": 24632}
    result = checkout(client, basket, **params)
    assert result.status_code == 200, result.text
    a, b = result.json()["orders"]
    assert sum(order["platform_discount"] for order in (a, b)) == 31_201
    assert a["final_amount"] == PRICE + a["shipping_fee"] - 20_000 - 6569
    assert checkout(client, basket, **params).status_code == 400
    assert client.post(f"/api/orders/{b['order_id']}/cancel", headers=headers(), json={"reason": "Hủy đơn"}).status_code == 200
    with session.begin() as db:
        assert db.get(Voucher, platform["id"]).used_count == 1
        assert db.get(Voucher, first["id"]).used_count == 1
        # Delivery/inspection routes release the same wallet record.
        from app.modules.escrow.service import credit_shop_payout
        from app.models import EscrowStatus

        shop = db.get(Shop, a["shop_id"])
        wallet = db.query(EscrowWallet).filter_by(order_id=a["order_id"]).one()
        assert wallet.amount == a["final_amount"]
        wallet.status = EscrowStatus.HELD
        db.flush()
        assert credit_shop_payout(db, wallet, shop, "Thanh toán thử nghiệm")
        base = PRICE + a["shipping_fee"] - a["shop_discount"]
        assert wallet.commission_fee == round(base * 0.05, 2)
        assert shop.wallet_balance == pytest.approx(base - wallet.commission_fee)
        assert not credit_shop_payout(db, wallet, shop, "Giao dịch lặp")
    with session() as db:
        assert db.query(WalletTransaction).filter_by(order_id=a["order_id"]).count() == 1


def test_concurrent_voucher_claim_and_release(mart):
    client, session = mart
    voucher = create_voucher(client, "ONCE", usage_limit=1)
    replies = race_checkout(client, [line(1), line(2)], platform_voucher="ONCE")
    assert sorted(reply.status_code for reply in replies) == [200, 400]
    winner = next(i for i, reply in enumerate(replies) if reply.status_code == 200)
    orders = replies[winner].json()["orders"]
    assert "hết lượt" in replies[1 - winner].json()["detail"]
    for index, order in enumerate(orders):
        response = client.post(f"/api/orders/{order['order_id']}/cancel", headers=headers(winner + 1), json={"reason": "Hủy đơn"})
        assert response.status_code == 200
        with session() as db:
            assert db.get(Voucher, voucher["id"]).used_count == 1 - index
            assert db.query(VoucherUsage).count() == 1 - index
    assert checkout(client, [line(1)], user=2 - winner, platform_voucher="ONCE").status_code == 200


def test_cancel_failed_cod_restores_inventory_and_voucher(mart):
    client, session = mart
    voucher = create_voucher(client, "CODRETURN", usage_limit=1)
    order_id = checkout(client, [line(1)], platform_voucher="CODRETURN").json()["orders"][0]["order_id"]
    with session.begin() as db:
        db.get(Order, order_id).status = OrderStatus.DELIVERY_FAILED
        db.add(Package(order_id=order_id, shop_id=1, shipper_id=6, package_token_hash="test-hash",
                       salt="test-salt", qr_code_data="test-label", status=PackageStatus.DELIVERY_FAILED))
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers(), json={"reason": "Trả kiện"}).status_code == 200
    with session() as db:
        assert db.get(Product, 1).stock_quantity == 20
        assert db.get(Voucher, voucher["id"]).used_count == 0
        assert db.query(Package).filter_by(order_id=order_id).one().status == PackageStatus.CANCELLED


def test_qa_permissions_reporting_and_moderation(mart):
    client, _ = mart
    path = "/api/products/1/questions"
    assert client.post(path, headers=headers(3), json={"question": "Còn hàng không?"}).status_code == 403
    question = client.post(path, headers=headers(), json={"question": "Còn hàng không?"}).json()
    assert client.get(path).json() == []
    answer = f"/api/shop/questions/{question['id']}/answer"
    assert client.put(answer, headers=headers(4), json={"answer": "Có ạ!"}).status_code == 404
    assert client.put(answer, headers=headers(), json={"answer": "Có ạ!"}).status_code == 403
    assert client.put(answer, headers=headers(3), json={"answer": "Có ạ!"}).json()["answer"] == "Có ạ!"
    assert client.get(path).json()[0]["question"] == question["question"]
    report = f"/api/reports/question/{question['id']}"
    assert client.post(report, headers=headers(2), json={"reason": "Cần xem lại"}).status_code == 200
    assert client.post(report, headers=headers(2), json={"reason": "Lặp"}).status_code == 409
    blocked = client.post(path, headers=headers(), json={"question": "Đồ ngu!"}).json()
    assert blocked["moderation_status"] == "PENDING"
    assert {item["id"] for item in client.get("/api/admin/moderation", headers=headers(5)).json()} == {question["id"], blocked["id"]}
    moderate = f"/api/admin/moderation/question/{question['id']}"
    assert client.put(moderate, headers=headers(3), json={"hidden": True}).status_code == 403
    assert client.put(moderate, headers=headers(5), json={"hidden": True}).json()["status"] == "HIDDEN"
    assert client.get(path).json() == []
    assert client.put(moderate, headers=headers(5), json={"hidden": False}).status_code == 200
    assert len(client.get(path).json()) == 1


def test_review_photos_and_rating_after_hide(mart):
    client, session = mart
    first = checkout(client, [line(1)]).json()["orders"][0]["order_id"]
    second = checkout(client, [line(1)], user=2).json()["orders"][0]["order_id"]
    data = {"product_id": 1, "order_id": first, "comment": "Đóng gói tốt", "rating": 5}
    with session.begin() as db:
        db.get(Order, first).status = OrderStatus.DELIVERED_VERIFIED
        db.get(Order, second).status = OrderStatus.COMPLETED
    assert client.post("/api/reviews", headers=headers(), json=data).status_code == 400
    with session.begin() as db:
        db.get(Order, first).status = OrderStatus.COMPLETED
    image = BytesIO()
    Image.new("RGB", (8, 8), "red").save(image, "PNG")
    upload = "/api/reviews/upload-image"
    assert client.post(upload, headers=headers(), files={"file": ("fake.png", b"bad")}).status_code == 400
    photo = client.post(upload, headers=headers(), files={"file": ("photo.png", image.getvalue())}).json()["url"]
    assert client.post("/api/reviews", headers=headers(), json={**data, "photo_urls": [photo] * 4}).status_code == 422
    assert client.post("/api/reviews", headers=headers(2), json={**data, "order_id": second, "photo_urls": [photo]}).status_code == 400
    approved = client.post("/api/reviews", headers=headers(), json={**data, "photo_urls": [photo]}).json()
    assert approved["photo_urls"] == [photo]
    pending = client.post("/api/reviews", headers=headers(2), json={
        **data, "order_id": second, "comment": "ngu ngốc", "rating": 1,
    }).json()
    assert pending["moderation_status"] == "PENDING"
    assert client.get("/api/products/1").json()["average_rating"] == 5
    assert client.post(f"/api/reports/review/{approved['id']}", headers=headers(2), json={"reason": "Kiểm tra"}).status_code == 200
    client.put(f"/api/admin/moderation/review/{pending['id']}", headers=headers(5), json={"hidden": False})
    assert client.get("/api/products/1").json()["average_rating"] == 3
    client.put(f"/api/admin/moderation/review/{approved['id']}", headers=headers(5), json={"hidden": True})
    assert client.get("/api/products/1").json()["average_rating"] == 1
    assert client.get("/api/discovery/products?category_id=2&min_rating=2").json() == []
    assert [r["id"] for r in client.get("/api/reviews/product/1").json()] == [pending["id"]]


def test_upgrade_existing_sqlite_preserves_rows(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as db:
        db.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, price FLOAT)"))
        db.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, total_amount FLOAT)"))
        db.execute(text("CREATE TABLE reviews (id INTEGER PRIMARY KEY, comment TEXT)"))
        db.execute(text("INSERT INTO products VALUES (1, 123000)"))
        db.execute(text("INSERT INTO orders VALUES (1, 123000)"))
        db.execute(text("INSERT INTO reviews VALUES (1, 'ok')"))
    Base.metadata.create_all(engine)
    ensure_columns(engine)
    ensure_columns(engine)
    with engine.connect() as db:
        assert db.execute(text("SELECT price, category_id FROM products")).one() == (123000, None)
        assert db.execute(text("SELECT total_amount, platform_discount FROM orders")).one() == (123000, 0)
        assert db.execute(text("SELECT comment, moderation_status FROM reviews")).one() == ("ok", "PUBLIC")
    assert {"categories", "product_variants", "vouchers", "otp_challenges"} <= set(inspect(engine).get_table_names())
    engine.dispose()
