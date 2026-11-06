"""
Attack scenarios that used to succeed. Each test performs the attack and asserts it now fails.
Runs in-process against the throwaway database set up by conftest.py.
"""
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Product, User, WalletTransaction
from seed_data import seed

PASSWORD = "Password123!"
client = TestClient(app)


def login(email, password=PASSWORD):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    client.cookies.clear()  # Rely only on explicit headers, so "no auth" really means none.
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="module", autouse=True)
def seeded_db():
    seed()
    with SessionLocal() as db:  # Enough stock for every order these tests create.
        db.query(Product).update({Product.stock_quantity: 1000})
        db.commit()


@pytest.fixture(scope="module")
def auth(seeded_db):
    return {
        "buyer": login("buyer@customer.vn"),
        "shop": login("shop1@techstore.vn"),
        "other_shop": login("shop2@fashionhub.vn"),
        "shipper": login("shipper@fastship.vn"),
        "admin": login("admin@ecommerce.vn"),
    }


@pytest.fixture(scope="module")
def stranger(seeded_db):
    res = client.post("/api/auth/register", json={
        "email": "stranger@test.vn", "password": PASSWORD, "full_name": "Stranger", "role": "Buyer"
    })
    assert res.status_code == 200, res.text
    return login("stranger@test.vn")


def shop_product_id(auth):
    return client.get("/api/shop/products", headers=auth["shop"]).json()[0]["id"]


def new_order(auth):
    res = client.post("/api/orders/checkout", json={
        "items": [{"product_id": shop_product_id(auth), "quantity": 1}],
        "shipping_address": "Số 99 Đường Xuân Thủy, Cầu Giấy, Hà Nội",
        "phone": "0912345678",
        "buyer_latitude": 21.036,
        "buyer_longitude": 105.795,
        "payment_method": "WALLET_ESCROW",
    }, headers=auth["buyer"])
    assert res.status_code == 200, res.text
    return res.json()["orders"][0]["order_id"]


def packed_order(auth):
    order_id = new_order(auth)
    res = client.post(f"/api/shop/orders/{order_id}/pack", headers=auth["shop"])
    assert res.status_code == 200, res.text
    return order_id, res.json()["qr_code_data"]


def in_transit_order(auth):
    order_id, token = packed_order(auth)
    res = client.post("/api/shipper/handshake-pickup", json={"qr_token": token}, headers=auth["shipper"])
    assert res.status_code == 200, res.text
    return order_id, token


def delivered_order(auth):
    order_id, token = in_transit_order(auth)
    res = client.post("/api/buyer/verify-package", json={"qr_token": token}, headers=auth["buyer"])
    assert res.status_code == 200, res.text
    return order_id


def file_dispute(auth, order_id):
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "Tráo hàng", "notes": "n"},
                      headers=auth["buyer"])
    assert res.status_code == 200, res.text
    return res.json()["id"]


def resolve(auth, dispute_id, action, status="RESOLVED"):
    return client.post(f"/api/disputes/{dispute_id}/resolve",
                       json={"status": status, "action": action, "admin_notes": "n"}, headers=auth["admin"])


def wallet(auth):
    return client.get("/api/shop/profile", headers=auth["shop"]).json()["wallet_balance"]


def escrow(auth, order_id):
    return client.get(f"/api/escrow/order/{order_id}", headers=auth["admin"]).json()


# ----------------- Account takeover -----------------

def test_forgot_password_response_does_not_contain_token(auth):
    res = client.post("/api/auth/forgot-password", json={"email": "admin@ecommerce.vn"})
    assert res.status_code == 200
    with SessionLocal() as db:
        token = db.query(User).filter(User.email == "admin@ecommerce.vn").first().reset_token
    assert token and token not in res.text
    assert "reset_token" not in res.json()


def test_forgot_password_reply_does_not_reveal_whether_email_exists():
    known = client.post("/api/auth/forgot-password", json={"email": "buyer@customer.vn"})
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@nowhere.vn"})
    assert known.json() == unknown.json()


def test_reset_password_still_works_with_delivered_token(stranger):
    client.post("/api/auth/forgot-password", json={"email": "stranger@test.vn"})
    with SessionLocal() as db:
        token = db.query(User).filter(User.email == "stranger@test.vn").first().reset_token
    res = client.post("/api/auth/reset-password", json={"reset_token": token, "new_password": PASSWORD})
    assert res.status_code == 200
    login("stranger@test.vn")


def test_cannot_self_register_as_admin():
    res = client.post("/api/auth/register", json={
        "email": "evil@test.vn", "password": PASSWORD, "full_name": "Evil", "role": "Admin"
    })
    assert res.status_code == 403
    assert client.post("/api/auth/login", json={"email": "evil@test.vn", "password": PASSWORD}).status_code == 401


# ----------------- QR token exposure -----------------

def test_waybill_only_readable_by_owning_shop_and_admin(auth, stranger):
    order_id, token = packed_order(auth)
    url = f"/api/discovery/waybill/{order_id}"

    assert client.get(url).status_code == 401
    for headers in (auth["buyer"], auth["shipper"], auth["other_shop"], stranger):
        res = client.get(url, headers=headers)
        assert res.status_code == 403
        assert token not in res.text

    for headers in (auth["shop"], auth["admin"]):
        res = client.get(url, headers=headers)
        assert res.status_code == 200
        assert res.json()["anti_tamper_qr"]["qr_token"] == token


def test_buyer_and_shipper_apis_do_not_expose_qr_token(auth):
    _, packed_token = packed_order(auth)
    _, transit_token = in_transit_order(auth)

    for url, headers in [
        ("/api/buyer/orders", auth["buyer"]),
        ("/api/shipper/packages", auth["shipper"]),
        ("/api/shipper/available-packages", auth["shipper"]),
        ("/api/shipper/active-deliveries", auth["shipper"]),
    ]:
        res = client.get(url, headers=headers)
        assert res.status_code == 200
        assert packed_token not in res.text and transit_token not in res.text, url
        assert "qr_code_data" not in res.text and "qr_image_base64" not in res.text, url


# ----------------- Dispute abuse -----------------

def test_stranger_cannot_dispute_someone_elses_order(auth, stranger):
    order_id = new_order(auth)
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "x", "notes": "y"}, headers=stranger)
    assert res.status_code == 403
    assert escrow(auth, order_id)["status"] == "HELD"


def test_cannot_open_second_dispute_while_one_is_open(auth):
    order_id = new_order(auth)
    file_dispute(auth, order_id)
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "x", "notes": "y"}, headers=auth["buyer"])
    assert res.status_code == 409


def test_disputed_order_is_frozen(auth):
    order_id, token = in_transit_order(auth)
    file_dispute(auth, order_id)
    before = wallet(auth)

    assert client.post("/api/buyer/verify-package", json={"qr_token": token},
                       headers=auth["buyer"]).status_code == 400
    assert client.post(f"/api/orders/{order_id}/cancel", json={"reason": "x"},
                       headers=auth["buyer"]).status_code == 400
    assert wallet(auth) == before
    assert escrow(auth, order_id)["status"] == "DISPUTED"


# ----------------- Money integrity -----------------

def test_rejecting_dispute_after_release_does_not_pay_twice(auth):
    start = wallet(auth)
    order_id = delivered_order(auth)
    paid = wallet(auth)
    assert paid > start

    res = resolve(auth, file_dispute(auth, order_id), "REJECT_DISPUTE", "REJECTED")
    assert res.status_code == 200
    assert wallet(auth) == paid
    assert escrow(auth, order_id)["status"] == "RELEASED"


def test_held_funds_are_paid_exactly_once_when_dispute_rejected(auth):
    order_id, _ = in_transit_order(auth)
    start = wallet(auth)
    assert resolve(auth, file_dispute(auth, order_id), "RELEASE_TO_SHOP").status_code == 200
    assert wallet(auth) == pytest.approx(start + escrow(auth, order_id)["net_payout"])


@pytest.mark.parametrize("action, status", [("REFUND_BUYER", "RESOLVED"), ("FLAG_FRAUD", "FRAUD_FLAGGED")])
def test_refund_after_release_takes_payout_back(auth, action, status):
    start = wallet(auth)
    order_id = delivered_order(auth)
    payout = escrow(auth, order_id)["net_payout"]
    assert wallet(auth) == pytest.approx(start + payout)

    assert resolve(auth, file_dispute(auth, order_id), action, status).status_code == 200

    assert wallet(auth) == pytest.approx(start)
    assert escrow(auth, order_id)["status"] == "REFUNDED"
    with SessionLocal() as db:
        tx = db.query(WalletTransaction).filter_by(order_id=order_id, transaction_type="PAYOUT_CLAWBACK").one()
        assert tx.amount == pytest.approx(-payout)
        assert tx.balance_after == pytest.approx(start)


def test_refund_of_unreleased_funds_does_not_touch_shop_wallet(auth):
    order_id, _ = in_transit_order(auth)
    before = wallet(auth)
    assert resolve(auth, file_dispute(auth, order_id), "REFUND_BUYER").status_code == 200
    assert wallet(auth) == before
    assert escrow(auth, order_id)["status"] == "REFUNDED"


def test_verdict_can_only_be_given_once(auth):
    order_id = delivered_order(auth)
    dispute_id = file_dispute(auth, order_id)
    assert resolve(auth, dispute_id, "REFUND_BUYER").status_code == 200
    after_refund = wallet(auth)

    for action in ("RELEASE_TO_SHOP", "REJECT_DISPUTE", "REFUND_BUYER", "FLAG_FRAUD"):
        assert resolve(auth, dispute_id, action).status_code == 409
    assert wallet(auth) == after_refund


def test_unknown_verdict_action_is_rejected(auth):
    order_id = new_order(auth)
    assert resolve(auth, file_dispute(auth, order_id), "PAY_EVERYONE").status_code == 400


def test_admin_endpoints_keep_wallet_consistent(auth):
    start = wallet(auth)
    order_id = delivered_order(auth)

    # Releasing again changes nothing; refunding takes the payout back.
    assert client.post(f"/api/escrow/order/{order_id}/release", headers=auth["admin"]).status_code == 200
    assert wallet(auth) == pytest.approx(start + escrow(auth, order_id)["net_payout"])
    assert client.post(f"/api/escrow/order/{order_id}/refund", headers=auth["admin"]).status_code == 200
    assert wallet(auth) == pytest.approx(start)

    # Funds already refunded can no longer be released to the shop.
    assert client.post(f"/api/escrow/order/{order_id}/release", headers=auth["admin"]).status_code == 409
    assert wallet(auth) == pytest.approx(start)


# ----------------- Order privacy and state -----------------

def test_only_parties_to_an_order_can_read_it(auth, stranger):
    order_id = new_order(auth)
    for path in (f"/api/orders/{order_id}", f"/api/orders/{order_id}/history"):
        assert client.get(path, headers=stranger).status_code == 403
        assert client.get(path, headers=auth["other_shop"]).status_code == 403
        assert client.get(path, headers=auth["shipper"]).status_code == 403  # Not assigned yet.
        for party in ("buyer", "shop", "admin"):
            assert client.get(path, headers=auth[party]).status_code == 200


def test_delivered_order_cannot_be_reported_as_failed(auth):
    order_id = delivered_order(auth)
    package_id = client.get(f"/api/buyer/orders", headers=auth["buyer"]).json()
    package_id = next(o for o in package_id if o["id"] == order_id)["package"]["id"]
    res = client.post("/api/shipper/delivery-failed", json={"package_id": package_id, "reason": "x", "notes": "y"},
                      headers=auth["shipper"])
    assert res.status_code == 400


def test_audit_log_is_append_only(auth):
    from app.models import AuditLog
    delivered_order(auth)
    with SessionLocal() as db:
        entry = db.query(AuditLog).first()
        entry.details = "edited"
        with pytest.raises(ValueError):
            db.commit()
        db.rollback()
        db.delete(db.query(AuditLog).first())
        with pytest.raises(ValueError):
            db.commit()


def test_admin_metrics_expose_every_figure_the_dashboard_shows(auth):
    metrics = client.get("/api/admin/metrics", headers=auth["admin"]).json()
    for key in ("total_gmv", "total_commission", "net_seller_payout", "total_escrow_holding",
                "safe_delivery_rate", "open_dispute_count", "status_distribution"):
        assert key in metrics, key
