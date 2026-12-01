import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from threading import Barrier

import pytest
from PIL import Image
from sqlalchemy import create_engine, text

from app.database import ensure_columns
from app.models import AuditLog, EscrowWallet, Order, OrderStatusHistory, Product, Voucher
from test_course_features import checkout, create_voucher, headers, line, mart, password_hash


def register_shop(client, email="new-shop@example.com", name="Hoa Mùa Mới"):
    body = {
        "email": email, "password": "Local-test-password!", "full_name": name,
        "phone": "0901234567", "role": "Shop",
    }
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 200, response.text
    client.cookies.clear()
    login = client.post("/api/auth/login", json={"email": email, "password": body["password"]})
    assert login.status_code == 200, login.text
    client.cookies.clear()
    auth = headers(token=login.json()["access_token"])
    return auth, client.get("/api/shop/profile", headers=auth).json()


def add_product(client, auth, **changes):
    response = client.post("/api/shop/products", headers=auth, json={
        "name": "Giỏ hoa", "price": 100_000, "stock_quantity": 5, "category": "Sách", **changes,
    })
    assert response.status_code == 200, response.text
    return response.json()["id"]


def make_order(client, product_id=1, quantity=1, **kwargs):
    response = checkout(client, [line(product_id, quantity)], **kwargs)
    assert response.status_code == 200, response.text
    return response.json()["orders"][0]["order_id"]


def test_upgrade_defaults_keep_existing_shops_and_products_public(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE shops (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE products (id INTEGER PRIMARY KEY, original_price FLOAT)")
        connection.exec_driver_sql("CREATE TABLE orders (id INTEGER PRIMARY KEY)")
        for table in ("shops", "products", "orders"):
            connection.exec_driver_sql(f"INSERT INTO {table} (id) VALUES (1)")
        ensure_columns(connection)
        assert connection.execute(text("SELECT status FROM shops")).scalar_one() == "ACTIVE"
        connection.exec_driver_sql("UPDATE shops SET status = 'SUSPENDED'")
        ensure_columns(connection)
        assert connection.execute(text("SELECT status FROM shops")).scalar_one() == "SUSPENDED"
        assert connection.execute(text("SELECT is_visible FROM products")).scalar_one() == 1
        assert connection.execute(text("SELECT confirmed_at FROM orders")).scalar_one() is None
    engine.dispose()


def test_profile_logo_upload_and_public_projection(mart):
    client, _ = mart
    image = BytesIO()
    Image.new("RGB", (8, 8), "green").save(image, "PNG")
    upload = client.post("/api/shop/profile/logo", headers=headers(3),
                         files={"file": ("logo.png", image.getvalue(), "image/png")})
    assert upload.status_code == 200, upload.text
    logo = upload.json()["url"]
    assert client.post("/api/shop/profile/logo", headers=headers(3),
                       files={"file": ("logo.png", b"invalid", "image/png")}).status_code == 400
    assert client.put("/api/shop/profile", headers=headers(4), json={"logo": logo}).status_code == 422
    changes = {
        "shop_name": "Gian hàng Việt", "address": "12 Tràng Tiền, Hà Nội",
        "description": "Sản phẩm thủ công", "phone": "0912345678", "logo": logo,
    }
    profile = client.put("/api/shop/profile", headers=headers(3),
                         json={**changes, "wallet_balance": 5, "shop_secret": "x", "status": "SUSPENDED"})
    assert profile.status_code == 200, profile.text
    assert {key: profile.json()[key] for key in changes} == changes
    assert profile.json()["status"] == "ACTIVE"
    assert client.get("/api/shop/profile", headers=headers(3)).json() == profile.json()
    public = client.get("/api/discovery/shops/1").json()
    assert public["description"] == changes["description"]
    assert public["logo"] == logo
    assert "phone" not in public
    for body in (profile.json(), public):
        assert {"wallet_balance", "shop_secret"}.isdisjoint(body)


def test_moderation_and_purchase_gate(mart):
    client, session = mart
    seller, profile = register_shop(client)
    assert profile["status"] == "PENDING"
    shop_id = profile["id"]
    assert client.put("/api/shop/profile", headers=seller, json={"description": "Đang chuẩn bị"}).status_code == 200
    product_id = add_product(client, seller)
    draft = add_product(client, seller, name="Bản nháp", is_visible=False)
    assert client.put(f"/api/shop/products/{draft}", headers=seller, json={"price": 300_000}).status_code == 200
    assert client.get("/api/shop/orders", headers=seller).json() == []

    def assert_unavailable():
        assert client.get(f"/api/discovery/shops/{shop_id}").status_code == 404
        assert client.get("/api/discovery/shops").json().count({"id": shop_id, "shop_name": profile["shop_name"]}) == 0
        assert client.get("/api/discovery/products", params={"shop_id": shop_id}).json() == []
        assert client.get(f"/api/products/{product_id}").status_code == 404
        assert client.get("/api/discovery/suggestions", params={"q": "Giỏ hoa"}).json() == []
        assert client.post("/api/orders/cart-availability", json={"product_ids": [1, product_id]}).json() == [1]
        assert client.post("/api/orders/shipping-quote", json={"product_ids": [product_id]}).json() == []
        assert checkout(client, [line(1), line(product_id)]).status_code == 404
        assert client.post("/api/vouchers/preview", headers=headers(), json={"items": [line(product_id)]}).status_code == 404

    assert_unavailable()
    resubmit = "/api/shop/profile/resubmit"
    assert client.post(resubmit, headers=seller).status_code == 409
    route = f"/api/admin/shops/{shop_id}"
    assert client.get("/api/admin/shops", headers=seller).status_code == 403
    assert client.post(f"{route}/approve", headers=seller).status_code == 403
    listing = client.get("/api/admin/shops?status=PENDING", headers=headers(5)).json()
    assert [shop["id"] for shop in listing] == [shop_id]
    assert {"wallet_balance", "shop_secret"}.isdisjoint(listing[0])
    assert client.post(f"{route}/approve", headers=headers(5)).json()["status"] == "ACTIVE"
    assert client.post(resubmit, headers=seller).status_code == 409
    assert client.get(f"/api/products/{product_id}").status_code == 200
    assert client.get(f"/api/products/{draft}").status_code == 404
    order_id = make_order(client, product_id)
    suspended = client.post(f"{route}/suspend", headers=headers(5), json={"reason": "Kiểm tra khiếu nại"})
    assert suspended.json()["status"] == "SUSPENDED"
    assert suspended.json()["reject_reason"] == "Kiểm tra khiếu nại"
    assert client.get("/api/shop/profile", headers=seller).json()["reject_reason"] == "Kiểm tra khiếu nại"
    assert client.post(resubmit, headers=seller).status_code == 409
    assert_unavailable()
    assert client.post(f"/api/shop/orders/{order_id}/confirm", headers=seller).status_code == 200
    assert client.post(f"{route}/reactivate", headers=headers(5)).json()["status"] == "ACTIVE"
    assert client.get(f"/api/products/{product_id}").status_code == 200
    assert client.post(f"{route}/approve", headers=headers(5)).status_code == 409
    with session() as db:
        logs = db.query(AuditLog).filter(AuditLog.event_type.like("SHOP_%")).order_by(AuditLog.id).all()
        assert [log.event_type for log in logs] == ["SHOP_APPROVE", "SHOP_SUSPEND", "SHOP_REACTIVATE"]
        assert all(log.user_id == 5 for log in logs)


def test_rejected_shop_can_only_be_resubmitted_by_its_owner(mart):
    client, session = mart
    rejected, submitted = register_shop(client, email="rejected@example.com")
    shop_id = submitted["id"]
    product_id = add_product(client, rejected)
    reject_route = f"/api/admin/shops/{shop_id}/reject"
    assert client.post(reject_route, headers=headers(5), json={"reason": " "}).status_code == 422
    assert client.post(reject_route, headers=headers(5)).status_code == 422
    result = client.post(reject_route, headers=headers(5), json={"reason": "Thiếu giấy tờ"})
    assert result.json()["status"] == "REJECTED"
    assert client.get("/api/shop/profile", headers=rejected).json()["reject_reason"] == "Thiếu giấy tờ"
    assert [row["id"] for row in client.get("/api/admin/shops?status=REJECTED", headers=headers(5)).json()] == [shop_id]
    assert client.get(f"/api/discovery/shops/{shop_id}").status_code == 404
    assert client.get(f"/api/discovery/products/{product_id}").status_code == 404
    assert checkout(client, [line(product_id)]).status_code == 404
    assert client.post(f"/api/admin/shops/{shop_id}/reactivate", headers=headers(5)).status_code == 409

    path = "/api/shop/profile/resubmit"
    assert client.post(path, headers=headers()).status_code == 403
    assert client.post(path, headers=headers(4), json={"shop_id": shop_id}).status_code == 409
    assert client.get("/api/shop/profile", headers=rejected).json()["status"] == "REJECTED"
    result = client.post(path, headers=rejected)
    assert result.status_code == 200
    assert result.json()["status"] == "PENDING"
    assert result.json()["reject_reason"] is None
    assert client.post(path, headers=rejected).status_code == 409
    assert [row["id"] for row in client.get("/api/admin/shops?status=PENDING", headers=headers(5)).json()] == [shop_id]

    with session() as db:
        logs = db.query(AuditLog).filter(AuditLog.event_type.like("SHOP_%")).order_by(AuditLog.id).all()
        assert [log.event_type for log in logs] == ["SHOP_REJECT", "SHOP_RESUBMITTED"]
        assert logs[0].user_id == 5
        assert json.loads(logs[0].details)["reason"] == "Thiếu giấy tờ"
        assert logs[1].user_id == submitted["owner_id"]
        details = json.loads(logs[1].details)
        assert (details["shop_id"], details["old_status"], details["new_status"]) == (shop_id, "REJECTED", "PENDING")


def test_seller_product_category_must_exist_in_tree(mart):
    client, _ = mart
    seller = headers(3)
    create = "/api/shop/products"
    body = {"name": "Sách mới", "price": 100_000, "stock_quantity": 5}
    tree = client.get("/api/discovery/category-tree").json()
    for changes in (
        {"category": "Danh mục tự tạo"},
        {"category": "Danh mục tự tạo", "category_id": 2},
        {"category": "Sách", "category_id": 2},
        {"category": "Sách", "category_id": 9999},
    ):
        assert client.post(create, headers=seller, json={**body, **changes}).status_code == 400
        assert client.put(f"{create}/1", headers=seller, json=changes).status_code == 400
    assert client.get("/api/discovery/category-tree").json() == tree
    product_id = add_product(client, seller)
    assert client.get(f"/api/discovery/products/{product_id}").json()["subcategory"] is None
    assert client.put(f"{create}/{product_id}", headers=seller, json={
        "category": "Điện thoại & Phụ kiện", "category_id": 2,
    }).status_code == 200
    detail = client.get(f"/api/discovery/products/{product_id}").json()
    assert (detail["category"], detail["subcategory"], detail["name"]) == ("Điện thoại & Phụ kiện", "Ốp lưng", "Giỏ hoa")


def test_shop_ownership_on_all_mutating_routes(mart):
    client, _ = mart
    target = "/api/shop/products/2"
    variant = client.post(f"{target}/variants", headers=headers(4), json={
        "name": "Xanh", "sku": "BLUE", "price": 300_000, "stock": 2,
    }).json()["id"]
    for method, path, body in [
        ("PUT", target, {"name": "Đổi tên"}), ("PATCH", f"{target}/visibility", {"is_visible": False}),
        ("PATCH", f"{target}/stock", {"delta": -1}), ("DELETE", target, None),
        ("GET", f"{target}/stock-history", None),
        ("PATCH", "/api/shop/products/1/stock", {"variant_id": variant, "delta": -1}),
    ]:
        assert client.request(method, path, headers=headers(3), json=body).status_code == 404
    order_id = make_order(client)
    for action in ("confirm", "reject", "pack"):
        response = client.post(f"/api/shop/orders/{order_id}/{action}", headers=headers(4), json={"reason": "Thử"})
        assert response.status_code == 404


def test_product_edit_hide_delete_and_order_retention(mart):
    client, _ = mart
    seller = headers(3)
    route = "/api/shop/products/1"
    response = client.put(route, headers=seller, json={
        "name": "Sản phẩm mới", "description": "Mô tả mới", "price": 80_000, "original_price": 100_000,
        "category_id": 3, "images": ["/static/catalog/sample.jpg"],
    })
    assert response.status_code == 200, response.text
    assert response.json()["images_list"] == ["/static/catalog/sample.jpg"]
    assert response.json()["category_id"] == 3
    assert response.json()["discount_percent"] == 20
    assert client.put(route, headers=seller, json={"category_id": 1}).status_code == 400
    order_id = make_order(client)
    assert client.patch(f"{route}/visibility", headers=seller, json={"is_visible": False}).status_code == 200
    assert client.get("/api/products/1").status_code == 404
    assert client.get("/api/products/1/questions").status_code == 404
    assert checkout(client, [line(1)]).status_code == 404
    held_order = client.get("/api/buyer/orders", headers=headers()).json()[0]
    assert held_order["id"] == order_id and held_order["items"][0]["product_name"] == "Sản phẩm mới"
    blocked = client.delete(route, headers=seller)
    assert blocked.status_code == 409 and "ẩn sản phẩm" in blocked.json()["detail"]
    assert client.patch(f"{route}/visibility", headers=seller, json={"is_visible": True}).status_code == 200
    assert client.get("/api/products/1").status_code == 200

    unsold = add_product(client, seller)
    assert client.post(f"/api/products/{unsold}/questions", headers=headers(), json={"question": "Còn không?"}).status_code == 200
    assert client.patch(f"/api/shop/products/{unsold}/stock", headers=seller, json={"delta": 1}).status_code == 200
    assert client.delete(f"/api/shop/products/{unsold}", headers=seller).status_code == 204
    assert client.get(f"/api/products/{unsold}").status_code == 404


@pytest.mark.parametrize("with_variant", [False, True])
def test_stock_adjustments_are_atomic_and_record_history(mart, with_variant):
    client, _ = mart
    seller = headers(3)
    path = "/api/shop/products/1/stock"
    variant_data = {}
    if with_variant:
        response = client.post("/api/shop/products/1/variants", headers=seller, json={
            "name": "Nhỏ", "sku": "SMALL", "price": 100_000, "stock": 20,
        })
        variant_data["variant_id"] = response.json()["id"]
        assert client.patch(path, headers=seller, json={"delta": -1}).status_code == 400
    assert client.patch(path, headers=seller, json={**variant_data, "delta": 1, "stock_quantity": 1}).status_code == 422
    initial = client.patch(path, headers=seller, json={**variant_data, "stock_quantity": 1, "reason": "Kiểm kê"})
    assert initial.json()["stock_quantity"] == 1
    barrier = Barrier(2)

    def adjust():
        barrier.wait(timeout=5)
        return client.patch(path, headers=seller, json={**variant_data, "delta": -1})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = [pool.submit(adjust) for _ in range(2)]
        results = [response.result(timeout=10) for response in responses]
    assert sorted(response.status_code for response in results) == [200, 409]
    product = client.get("/api/shop/products", headers=seller).json()
    assert next(row for row in product if row["id"] == 1)["stock_quantity"] == 0
    history = client.get(f"{path}-history", headers=seller).json()
    assert [row["delta"] for row in history] == [-1, -19]
    assert history[1]["reason"] == "Kiểm kê"
    assert all(row["variant_id"] == variant_data.get("variant_id") and row["user_id"] == 3 for row in history)


def test_confirmation_is_explicit_idempotent_and_filters_orders(mart):
    client, session = mart
    seller = headers(3)
    order_id = make_order(client)
    path = f"/api/shop/orders/{order_id}"
    assert client.post(f"{path}/pack", headers=seller).status_code == 409
    assert len(client.get("/api/shop/orders?status=awaiting_confirmation", headers=seller).json()) == 1
    confirmed = client.post(f"{path}/confirm", headers=seller)
    assert confirmed.json()["confirmed_at"]
    assert client.post(f"{path}/confirm", headers=seller).json() == confirmed.json()
    assert client.get("/api/shop/orders?status=awaiting_confirmation", headers=seller).json() == []
    assert client.get("/api/shop/orders?status=awaiting_packing", headers=seller).json()[0]["id"] == order_id
    packed = client.post(f"{path}/pack", headers=seller)
    assert packed.status_code == 200 and packed.json()["qr_code_data"]
    assert client.post(f"{path}/reject", headers=seller, json={"reason": "Hết hàng"}).status_code == 409
    assert client.get("/api/shop/orders?status=shipping", headers=seller).json()[0]["id"] == order_id
    with session() as db:
        history = db.query(OrderStatusHistory).filter(OrderStatusHistory.order_id == order_id).all()
        assert sum("đã xác nhận đơn hàng" in row.notes for row in history) == 1
        assert db.query(AuditLog).filter_by(order_id=order_id, event_type="ORDER_CONFIRMED", user_id=3).count() == 1


@pytest.mark.parametrize("method", ["WALLET_ESCROW", "COD"])
def test_seller_rejection_refunds_restores_variant_and_returns_voucher(mart, method):
    client, session = mart
    seller = headers(3)
    voucher = create_voucher(client, "TRA-HANG", usage_limit=1, per_user_limit=1)
    variant = client.post("/api/shop/products/1/variants", headers=seller, json={
        "name": "Nhỏ", "sku": "SMALL", "price": 100_000, "stock": 3,
    }).json()["id"]
    basket = [line(1, 2, variant_id=variant)]
    response = checkout(client, basket, payment_method=method, platform_voucher="TRA-HANG")
    assert response.status_code == 200, response.text
    order_id = response.json()["orders"][0]["order_id"]
    path = f"/api/shop/orders/{order_id}"
    assert client.post(f"{path}/confirm", headers=seller).status_code == 200
    assert client.post(f"{path}/reject", headers=seller, json={"reason": "   "}).status_code == 422
    rejected = client.post(f"{path}/reject", headers=seller, json={"reason": "Không đủ hàng đạt chuẩn"})
    assert rejected.json()["status"] == "CANCELLED"
    assert client.post(f"{path}/reject", headers=seller, json={"reason": "Thử lại"}).status_code == 409
    assert client.get("/api/shop/orders?status=cancelled", headers=seller).json()[0]["id"] == order_id
    buyer_order = client.get("/api/buyer/orders", headers=headers()).json()[0]
    assert buyer_order["escrow_status"] == "REFUNDED"
    assert "Không đủ hàng đạt chuẩn" in buyer_order["status_history"][-1]["notes"]
    with session() as db:
        escrow = db.query(EscrowWallet).filter_by(order_id=order_id).one()
        assert rejected.json()["refund_amount"] == (escrow.amount if method == "WALLET_ESCROW" else 0)
        assert db.get(Voucher, voucher["id"]).used_count == 0
        assert db.get(Product, 1).variants[0].stock == 3
    assert checkout(client, basket, payment_method=method, platform_voucher="TRA-HANG").status_code == 200


def test_stats_are_scoped_and_report_revenue_escrow_status_and_days(mart):
    client, session = mart
    completed = make_order(client, quantity=2, payment_method="WALLET_ESCROW")
    held = make_order(client, payment_method="WALLET_ESCROW")
    disputed = make_order(client, payment_method="WALLET_ESCROW")
    make_order(client, 2, payment_method="WALLET_ESCROW")
    cod = make_order(client)
    with session.begin() as db:
        db.get(Order, completed).status = "COMPLETED"
        db.get(Order, completed).escrow.status = "RELEASED"
        db.get(Order, completed).escrow.net_payout = 200_000
        db.get(Order, disputed).status = "DISPUTED"
        db.get(Order, disputed).escrow.status = "DISPUTED"
        db.get(Order, cod).created_at = datetime.utcnow() - timedelta(days=7)
        held_amount = db.get(Order, held).escrow.amount + db.get(Order, disputed).escrow.amount
    stats = client.get("/api/shop/stats", headers=headers(3)).json()
    assert stats["released_revenue"] == 200_000
    assert stats["held_escrow"] == held_amount
    assert stats["order_counts"] == {"COMPLETED": 1, "PAID_ESCROW": 1, "PENDING": 1, "DISPUTED": 1}
    assert stats["order_groups"]["awaiting_confirmation"] == 2
    assert stats["top_products"] == [{"product_id": 1, "name": "Ốp điện thoại", "quantity": 2}]
    assert len(stats["orders_last_7_days"]) == 7
    assert [row["count"] for row in stats["orders_last_7_days"]] == [0, 0, 0, 0, 0, 0, 3]
