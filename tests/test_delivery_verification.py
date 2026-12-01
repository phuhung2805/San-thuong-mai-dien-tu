"""
Handshake 2: the buyer checks and accepts the parcel; escrow is released when the buyer confirms
or the inspection window ends. Covers valid, forged, wrong-order, expired, replayed and simultaneous scans.
Runs in-process against the throwaway database set up by conftest.py.
"""
import base64
import datetime
import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import AuditLog, EscrowWallet, Order, Package, Product, Shop, WalletTransaction
from app.modules.escrow.service import release_due_escrows
from app.security import generate_package_token
from seed_data import seed

client = TestClient(app)


def login(email):
    res = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    assert res.status_code == 200, res.text
    client.cookies.clear()
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="module", autouse=True)
def seeded_db():
    seed()
    with SessionLocal() as db:
        db.query(Product).update({Product.stock_quantity: 1000})
        db.commit()


@pytest.fixture(scope="module")
def auth(seeded_db):
    return {
        "buyer": login("buyer@customer.vn"),
        "shop": login("shop1@techstore.vn"),
        "shipper": login("shipper@fastship.vn"),
    }


def order_in_transit(auth):
    product_id = client.get("/api/shop/products", headers=auth["shop"]).json()[0]["id"]
    res = client.post("/api/orders/checkout", json={
        "items": [{"product_id": product_id, "quantity": 1}],
        "shipping_address": "Số 99 Đường Xuân Thủy, Cầu Giấy, Hà Nội",
        "phone": "0912345678",
        "payment_method": "WALLET_ESCROW",
    }, headers=auth["buyer"])
    assert res.status_code == 200, res.text
    order_id = res.json()["orders"][0]["order_id"]
    assert client.post(f"/api/shop/orders/{order_id}/confirm", headers=auth["shop"]).status_code == 200
    token = client.post(f"/api/shop/orders/{order_id}/pack", headers=auth["shop"]).json()["qr_code_data"]
    res = client.post("/api/shipper/handshake-pickup", json={"qr_token": token}, headers=auth["shipper"])
    assert res.status_code == 200, res.text
    return order_id, token


def scan(auth, token):
    return client.post("/api/buyer/verify-package", json={"qr_token": token}, headers=auth["buyer"])


def wallet(auth):
    shop_id = client.get("/api/shop/profile", headers=auth["shop"]).json()["id"]
    with SessionLocal() as db:
        return db.get(Shop, shop_id).wallet_balance


def sign_token(order_id, shop_id, secret, timestamp=None):
    payload = {"order_id": order_id, "shop_id": shop_id, "ts": timestamp or int(time.time()), "salt": "abc123"}
    message = f"ORDER:{order_id}|SHOP:{shop_id}|TS:{payload['ts']}|SALT:{payload['salt']}"
    payload["sig"] = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def shop_secret_of(order_id):
    with SessionLocal() as db:
        package = db.query(Package).filter(Package.order_id == order_id).one()
        shop = db.query(Shop).filter(Shop.id == package.shop_id).one()
        return shop.id, shop.shop_secret


def tamper_logged(order_id):
    with SessionLocal() as db:
        return db.query(AuditLog).filter_by(order_id=order_id, event_type="TAMPER_DETECTED").count() > 0


def confirm(auth, order_id):
    return client.post(f"/api/buyer/orders/{order_id}/confirm-receipt", headers=auth["buyer"])


def test_valid_scan_delivers_but_holds_money_until_buyer_confirms(auth):
    order_id, token = order_in_transit(auth)
    before = wallet(auth)

    res = scan(auth, token)

    assert res.status_code == 200
    assert res.json()["order_status"] == "DELIVERED_VERIFIED"
    assert res.json()["escrow_released"] is False
    assert res.json()["release_at"]
    assert wallet(auth) == before  # Not paid while the buyer inspects the goods.

    res = confirm(auth, order_id)
    assert res.status_code == 200
    assert res.json()["order_status"] == "COMPLETED"
    assert wallet(auth) == pytest.approx(before + res.json()["net_payout"])


def test_check_package_moves_nothing(auth):
    order_id, token = order_in_transit(auth)
    before = wallet(auth)

    res = client.post("/api/buyer/check-package", json={"qr_token": token}, headers=auth["buyer"])

    assert res.status_code == 200
    assert res.json()["genuine"] is True and res.json()["order_id"] == order_id
    assert res.json()["order_status"] == "IN_TRANSIT"
    assert scan(auth, token).json()["order_status"] == "DELIVERED_VERIFIED"  # Still acceptable afterwards.
    assert wallet(auth) == before


def test_check_package_rejects_forged_label(auth):
    order_id, _ = order_in_transit(auth)
    shop_id, _ = shop_secret_of(order_id)
    res = client.post("/api/buyer/check-package", json={"qr_token": sign_token(order_id, shop_id, "wrong")},
                      headers=auth["buyer"])
    assert res.status_code == 400
    assert tamper_logged(order_id)


def test_inspection_window_ends_with_automatic_payout(auth):
    order_id, token = order_in_transit(auth)
    before = wallet(auth)
    assert scan(auth, token).status_code == 200

    with SessionLocal() as db:
        release_due_escrows(db)
        assert wallet(auth) == before  # Window still open: nothing paid.
        late = datetime.datetime.utcnow() + datetime.timedelta(days=settings.INSPECTION_DAYS, minutes=1)
        assert release_due_escrows(db, now=late) >= 1

    with SessionLocal() as db:
        assert db.query(Order).get(order_id).status == "COMPLETED"
        payouts = db.query(WalletTransaction).filter_by(order_id=order_id, transaction_type="PAYOUT_RELEASE").all()
        assert len(payouts) == 1
    assert wallet(auth) > before


def test_cod_order_holds_no_money_until_the_parcel_is_received(auth):
    product_id = client.get("/api/shop/products", headers=auth["shop"]).json()[0]["id"]
    res = client.post("/api/orders/checkout", json={
        "items": [{"product_id": product_id, "quantity": 1}],
        "shipping_address": "Số 1 Cầu Giấy, Hà Nội", "phone": "0912345678", "payment_method": "COD",
    }, headers=auth["buyer"])
    order_id = res.json()["orders"][0]["order_id"]
    with SessionLocal() as db:
        assert db.query(EscrowWallet).filter_by(order_id=order_id).one().status == "AWAITING_COD"

    assert client.post(f"/api/shop/orders/{order_id}/confirm", headers=auth["shop"]).status_code == 200
    token = client.post(f"/api/shop/orders/{order_id}/pack", headers=auth["shop"]).json()["qr_code_data"]
    client.post("/api/shipper/handshake-pickup", json={"qr_token": token}, headers=auth["shipper"])
    assert scan(auth, token).status_code == 200
    with SessionLocal() as db:
        assert db.query(EscrowWallet).filter_by(order_id=order_id).one().status == "HELD"


def test_token_signed_with_wrong_key_is_rejected(auth):
    order_id, _ = order_in_transit(auth)
    shop_id, _ = shop_secret_of(order_id)
    before = wallet(auth)

    res = scan(auth, sign_token(order_id, shop_id, "not-the-shop-secret"))

    assert res.status_code == 400
    assert wallet(auth) == before
    assert tamper_logged(order_id)


def test_token_edited_to_another_order_is_rejected(auth):
    order_a, token_a = order_in_transit(auth)
    order_b, _ = order_in_transit(auth)
    payload = json.loads(base64.urlsafe_b64decode(token_a))
    payload["order_id"] = order_b
    forged = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()

    assert scan(auth, forged).status_code == 400
    assert tamper_logged(order_b)


def test_validly_signed_token_that_is_not_the_issued_label_is_rejected(auth):
    """A second, correctly signed token (e.g. a stolen shop secret) still is not this order's label."""
    order_id, _ = order_in_transit(auth)
    shop_id, secret = shop_secret_of(order_id)
    other_label, *_ = generate_package_token(order_id, shop_id, secret)

    assert scan(auth, other_label).status_code == 400
    assert tamper_logged(order_id)


def test_expired_token_is_rejected(auth):
    order_id, _ = order_in_transit(auth)
    shop_id, secret = shop_secret_of(order_id)
    too_old = int(time.time()) - (settings.QR_TOKEN_MAX_AGE_DAYS + 1) * 86400

    res = scan(auth, sign_token(order_id, shop_id, secret, timestamp=too_old))

    assert res.status_code == 400
    assert "expired" in res.json()["detail"]


def test_replaying_a_used_label_does_not_pay_again(auth):
    order_id, token = order_in_transit(auth)
    assert scan(auth, token).status_code == 200
    assert confirm(auth, order_id).status_code == 200
    paid = wallet(auth)

    assert scan(auth, token).status_code == 200  # Idempotent: reports it was already verified.
    assert confirm(auth, order_id).status_code == 200  # And confirming twice pays once.
    assert wallet(auth) == paid


def test_simultaneous_scans_pay_the_shop_exactly_once(auth):
    order_id, token = order_in_transit(auth)
    before = wallet(auth)

    def concurrent_scan(_):
        with TestClient(app) as thread_client:
            return thread_client.post("/api/buyer/verify-package", json={"qr_token": token},
                                      headers=auth["buyer"]).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(pool.map(concurrent_scan, range(5)))

    assert 200 in codes
    assert all(code in (200, 409) for code in codes), codes

    def concurrent_confirm(_):
        with TestClient(app) as thread_client:
            return thread_client.post(f"/api/buyer/orders/{order_id}/confirm-receipt",
                                      headers=auth["buyer"]).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert all(code == 200 for code in pool.map(concurrent_confirm, range(5)))
    with SessionLocal() as db:
        payouts = db.query(WalletTransaction).filter_by(order_id=order_id, transaction_type="PAYOUT_RELEASE").all()
        assert len(payouts) == 1
    assert wallet(auth) == pytest.approx(before + payouts[0].amount)
