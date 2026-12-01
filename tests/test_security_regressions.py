"""
Attack scenarios that used to succeed. Each test performs the attack and asserts it now fails.
Runs in-process against the throwaway database set up by conftest.py.
"""
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Product, Shop, User, WalletTransaction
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
    assert client.post(f"/api/shop/orders/{order_id}/confirm", headers=auth["shop"]).status_code == 200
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


def completed_order(auth):
    order_id = delivered_order(auth)
    res = client.post(f"/api/buyer/orders/{order_id}/confirm-receipt", headers=auth["buyer"])
    assert res.status_code == 200, res.text
    return order_id


def checkout(auth, items, payment_method="WALLET_ESCROW"):
    return client.post("/api/orders/checkout", json={
        "items": items, "shipping_address": "Số 99 Đường Xuân Thủy, Cầu Giấy, Hà Nội",
        "phone": "0912345678", "payment_method": payment_method,
    }, headers=auth["buyer"])


def file_dispute(auth, order_id):
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "Tráo hàng", "notes": "n"},
                      headers=auth["buyer"])
    assert res.status_code == 200, res.text
    return res.json()["id"]


def resolve(auth, dispute_id, action, status="RESOLVED"):
    return client.post(f"/api/disputes/{dispute_id}/resolve",
                       json={"status": status, "action": action, "admin_notes": "n"}, headers=auth["admin"])


def wallet(auth):
    shop_id = client.get("/api/shop/profile", headers=auth["shop"]).json()["id"]
    with SessionLocal() as db:
        return db.get(Shop, shop_id).wallet_balance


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


def test_reset_password_still_works_with_delivered_token():
    email = "forgetful@test.vn"
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "F", "role": "Buyer"})
    old_session = login(email)
    client.post("/api/auth/forgot-password", json={"email": email})
    with SessionLocal() as db:
        token = db.query(User).filter(User.email == email).first().reset_token
    res = client.post("/api/auth/reset-password", json={"reset_token": token, "new_password": PASSWORD})
    assert res.status_code == 200
    assert client.get("/api/auth/me", headers=old_session).status_code == 401  # Old sessions are signed out.
    assert client.get("/api/auth/me", headers=login(email)).status_code == 200


def test_password_change_revokes_old_tokens():
    email = "revoke@test.vn"
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "R", "role": "Buyer"})
    stolen = login(email)
    res = client.post("/api/auth/change-password", json={"old_password": PASSWORD, "new_password": "Another123!"},
                      headers=stolen)
    assert res.status_code == 200
    client.cookies.clear()
    assert client.get("/api/auth/me", headers=stolen).status_code == 401
    fresh = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=fresh).status_code == 200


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
    order_id, _ = in_transit_order(auth)
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "x", "notes": "y"}, headers=stranger)
    assert res.status_code == 403
    assert escrow(auth, order_id)["status"] == "HELD"


def test_cannot_open_second_dispute_while_one_is_open(auth):
    order_id, _ = in_transit_order(auth)
    file_dispute(auth, order_id)
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "x", "notes": "y"}, headers=auth["buyer"])
    assert res.status_code == 409


def test_rejected_dispute_cannot_be_filed_again(auth):
    order_id, _ = in_transit_order(auth)
    assert resolve(auth, file_dispute(auth, order_id), "REJECT_DISPUTE").status_code == 200
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "again", "notes": "y"}, headers=auth["buyer"])
    assert res.status_code == 409


def test_order_not_yet_shipped_cannot_be_disputed(auth):
    order_id = new_order(auth)
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "x", "notes": "y"}, headers=auth["buyer"])
    assert res.status_code == 400
    assert escrow(auth, order_id)["status"] == "HELD"


def test_completed_order_cannot_be_disputed(auth):
    order_id = completed_order(auth)
    res = client.post("/api/disputes", json={"order_id": order_id, "reason": "x", "notes": "y"}, headers=auth["buyer"])
    assert res.status_code == 400
    assert escrow(auth, order_id)["status"] == "RELEASED"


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

def test_rejected_dispute_on_received_parcel_pays_shop_exactly_once(auth):
    order_id = delivered_order(auth)
    start = wallet(auth)

    res = resolve(auth, file_dispute(auth, order_id), "REJECT_DISPUTE", "REJECTED")
    assert res.status_code == 200
    assert wallet(auth) == pytest.approx(start + escrow(auth, order_id)["net_payout"])
    assert escrow(auth, order_id)["status"] == "RELEASED"
    assert client.get(f"/api/orders/{order_id}", headers=auth["admin"]).json()["status"] == "COMPLETED"

    # Confirming afterwards, or the inspection window ending, pays nothing more.
    client.post(f"/api/buyer/orders/{order_id}/confirm-receipt", headers=auth["buyer"])
    assert wallet(auth) == pytest.approx(start + escrow(auth, order_id)["net_payout"])


@pytest.mark.parametrize("action", ["RELEASE_TO_SHOP", "REJECT_DISPUTE"])
def test_rejected_dispute_on_undelivered_parcel_pays_nothing(auth, action):
    order_id, token = in_transit_order(auth)
    start = wallet(auth)

    assert resolve(auth, file_dispute(auth, order_id), action).status_code == 200

    assert wallet(auth) == start  # The buyer never got the goods: the shop is not owed anything yet.
    assert escrow(auth, order_id)["status"] == "HELD"
    assert client.get(f"/api/orders/{order_id}", headers=auth["admin"]).json()["status"] == "IN_TRANSIT"
    # Delivery carries on normally.
    assert client.post("/api/buyer/verify-package", json={"qr_token": token},
                       headers=auth["buyer"]).json()["order_status"] == "DELIVERED_VERIFIED"


@pytest.mark.parametrize("action, status", [("REFUND_BUYER", "RESOLVED"), ("FLAG_FRAUD", "FRAUD_FLAGGED")])
def test_upheld_dispute_during_inspection_refunds_without_paying_shop(auth, action, status):
    order_id = delivered_order(auth)
    start = wallet(auth)

    assert resolve(auth, file_dispute(auth, order_id), action, status).status_code == 200

    assert wallet(auth) == start
    assert escrow(auth, order_id)["status"] == "REFUNDED"
    with SessionLocal() as db:
        assert db.query(WalletTransaction).filter_by(order_id=order_id).count() == 0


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
    order_id, _ = in_transit_order(auth)
    assert resolve(auth, file_dispute(auth, order_id), "PAY_EVERYONE").status_code == 400


def test_admin_endpoints_keep_wallet_consistent(auth):
    start = wallet(auth)
    order_id = delivered_order(auth)

    # Releasing again changes nothing; refunding takes the payout back.
    assert client.post(f"/api/escrow/order/{order_id}/release", headers=auth["admin"]).status_code == 200
    assert wallet(auth) == pytest.approx(start + escrow(auth, order_id)["net_payout"])
    payout = escrow(auth, order_id)["net_payout"]
    assert client.post(f"/api/escrow/order/{order_id}/refund", headers=auth["admin"]).status_code == 200
    assert wallet(auth) == pytest.approx(start)
    with SessionLocal() as db:
        tx = db.query(WalletTransaction).filter_by(order_id=order_id, transaction_type="PAYOUT_CLAWBACK").one()
        assert tx.amount == pytest.approx(-payout)
        assert tx.balance_after == pytest.approx(start)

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



# ----------------- Bugs found in the design review -----------------

def test_duplicate_cart_lines_cannot_oversell(auth):
    product_id = shop_product_id(auth)
    with SessionLocal() as db:
        db.query(Product).filter_by(id=product_id).update({Product.stock_quantity: 5})
        db.commit()
    try:
        res = checkout(auth, [{"product_id": product_id, "quantity": 5}, {"product_id": product_id, "quantity": 5}])
        assert res.status_code == 400
        with SessionLocal() as db:
            assert db.query(Product).get(product_id).stock_quantity == 5
    finally:
        with SessionLocal() as db:
            db.query(Product).filter_by(id=product_id).update({Product.stock_quantity: 1000})
            db.commit()


def test_concurrent_checkouts_cannot_sell_the_last_unit_twice(auth):
    from concurrent.futures import ThreadPoolExecutor
    product_id = shop_product_id(auth)
    with SessionLocal() as db:
        db.query(Product).filter_by(id=product_id).update({Product.stock_quantity: 1})
        db.commit()
    try:
        def buy(_):
            with TestClient(app) as c:
                return c.post("/api/orders/checkout", json={
                    "items": [{"product_id": product_id, "quantity": 1}],
                    "shipping_address": "Số 1 Cầu Giấy, Hà Nội", "phone": "0912345678",
                }, headers=auth["buyer"]).status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            codes = list(pool.map(buy, range(8)))
        assert codes.count(200) == 1, codes
        with SessionLocal() as db:
            assert db.query(Product).get(product_id).stock_quantity == 0
    finally:
        with SessionLocal() as db:
            db.query(Product).filter_by(id=product_id).update({Product.stock_quantity: 1000})
            db.commit()


def test_unknown_payment_method_is_rejected(auth):
    res = checkout(auth, [{"product_id": shop_product_id(auth), "quantity": 1}], payment_method="I_DID_NOT_PAY")
    assert res.status_code == 422


def test_admin_refund_before_shipping_restores_stock(auth):
    product_id = shop_product_id(auth)
    with SessionLocal() as db:
        before = db.query(Product).get(product_id).stock_quantity
    order_id = checkout(auth, [{"product_id": product_id, "quantity": 2}]).json()["orders"][0]["order_id"]
    assert client.post(f"/api/escrow/order/{order_id}/refund", headers=auth["admin"]).status_code == 200
    with SessionLocal() as db:
        assert db.query(Product).get(product_id).stock_quantity == before


def test_fraud_flag_survives_score_recalculation(auth):
    order_id = delivered_order(auth)
    assert resolve(auth, file_dispute(auth, order_id), "FLAG_FRAUD").status_code == 200
    with SessionLocal() as db:
        flagged = db.query(User).filter_by(email="shop1@techstore.vn").one().fraud_score
    assert client.post("/api/admin/recalculate-fraud-scores", headers=auth["admin"]).status_code == 200
    with SessionLocal() as db:
        assert db.query(User).filter_by(email="shop1@techstore.vn").one().fraud_score == flagged


def test_unassigned_shipper_sees_masked_address(auth):
    order_id, _ = packed_order(auth)
    for url in ("/api/shipper/available-packages", "/api/shipper/packages"):
        rows = client.get(url, headers=auth["shipper"]).json()
        row = next(r for r in rows if r["order_id"] == order_id)
        assert "99" not in row["delivery_address"], url
        assert "Cầu Giấy" in row["delivery_address"]


def test_shipper_can_reattempt_a_failed_delivery(auth):
    order_id, token = in_transit_order(auth)
    package_id = next(o for o in client.get("/api/buyer/orders", headers=auth["buyer"]).json()
                      if o["id"] == order_id)["package"]["id"]
    assert client.post("/api/shipper/delivery-failed", json={"package_id": package_id, "reason": "Vắng nhà"},
                       headers=auth["shipper"]).status_code == 200
    res = client.post(f"/api/shipper/packages/{package_id}/reattempt", headers=auth["shipper"])
    assert res.status_code == 200 and res.json()["order_status"] == "IN_TRANSIT"
    assert client.post("/api/buyer/verify-package", json={"qr_token": token},
                       headers=auth["buyer"]).json()["order_status"] == "DELIVERED_VERIFIED"


@pytest.mark.parametrize("url", ["/api/disputes/upload-evidence", "/api/shop/upload-image"])
def test_upload_rejects_non_images_and_oversized_files(auth, url):
    fake = client.post(url, files={"file": ("photo.png", b"<script>alert(1)</script>", "image/png")},
                       headers=auth["buyer"])
    assert fake.status_code == 400
    huge = client.post(url, files={"file": ("big.png", b"0" * (6 * 1024 * 1024), "image/png")},
                       headers=auth["buyer"])
    assert huge.status_code == 413


def test_upload_accepts_a_real_image(auth):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    res = client.post("/api/disputes/upload-evidence", files={"file": ("x.jpg", buf.getvalue(), "image/jpeg")},
                      headers=auth["buyer"])
    assert res.status_code == 200
    assert res.json()["url"].endswith(".png")  # Extension follows the real content, not the name.
    import os
    os.remove(os.path.join("app", "static", "uploads", res.json()["filename"]))


def test_safe_delivery_rate_counts_failures(auth):
    order_id, _ = in_transit_order(auth)
    package_id = next(o for o in client.get("/api/buyer/orders", headers=auth["buyer"]).json()
                      if o["id"] == order_id)["package"]["id"]
    client.post("/api/shipper/delivery-failed", json={"package_id": package_id, "reason": "x"}, headers=auth["shipper"])
    assert client.get("/api/admin/metrics", headers=auth["admin"]).json()["safe_delivery_rate"] < 100
