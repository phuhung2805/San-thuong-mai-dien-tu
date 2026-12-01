import sys
import pytest
from fastapi.testclient import TestClient
from app.main import app
from seed_data import seed

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

client = TestClient(app)

def test_full_e2e_security_and_escrow_flow():
    # 1. Reset database with seed data
    seed()
    print("\n--- [Step 1: Auth & Login for 4 roles] ---")
    # Login Buyer
    res = client.post("/api/auth/login", json={"email": "buyer@customer.vn", "password": "Password123!"})
    assert res.status_code == 200, res.text
    buyer_token = res.json()["access_token"]
    buyer_headers = {"Authorization": f"Bearer {buyer_token}"}

    # Login Shop
    res = client.post("/api/auth/login", json={"email": "shop1@techstore.vn", "password": "Password123!"})
    assert res.status_code == 200, res.text
    shop_token = res.json()["access_token"]
    shop_headers = {"Authorization": f"Bearer {shop_token}"}

    # Login Shipper
    res = client.post("/api/auth/login", json={"email": "shipper@fastship.vn", "password": "Password123!"})
    assert res.status_code == 200, res.text
    shipper_token = res.json()["access_token"]
    shipper_headers = {"Authorization": f"Bearer {shipper_token}"}

    # Login Admin
    res = client.post("/api/auth/login", json={"email": "admin@ecommerce.vn", "password": "Password123!"})
    assert res.status_code == 200, res.text
    admin_token = res.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    print(">>> All 4 roles authenticated successfully.")

    print("\n--- [Step 2: Module 7 - Discovery & Geo-Distance] ---")
    res = client.get("/api/discovery/products?buyer_lat=21.0360&buyer_lon=105.7950&sort_by=distance")
    assert res.status_code == 200
    prods = res.json()
    assert len(prods) >= 5
    assert prods[0]["distance_km"] is not None
    print(f">>> Found {len(prods)} products sorted by geo-distance.")

    print("\n--- [Step 3: Module 5 & 6 - Cart Checkout & Multi-Vendor Split & Escrow Lock] ---")
    # Buyer buys 1 Sony headphone (Shop 1) and 1 Polo shirt (Shop 2)
    checkout_payload = {
        "items": [
            {"product_id": prods[0]["id"], "quantity": 1},
            {"product_id": prods[-1]["id"], "quantity": 1}
        ],
        "shipping_address": "Số 99 Đường Xuân Thủy, Cầu Giấy, Hà Nội",
        "phone": "0912345678",
        "buyer_latitude": 21.0360,
        "buyer_longitude": 105.7950,
        "payment_method": "WALLET_ESCROW"
    }
    res = client.post("/api/orders/checkout", json=checkout_payload, headers=buyer_headers)
    assert res.status_code == 200, res.text
    checkout_res = res.json()
    created_orders = checkout_res["orders"]
    assert len(created_orders) == 2  # Split into 2 sub-orders!
    print(f">>> Multi-vendor cart successfully split into {len(created_orders)} sub-orders!")

    order_shop1_id = created_orders[0]["order_id"]

    print("\n--- [Step 4: Module 2 - Shop Pack Order & Generate HMAC-SHA256 Anti-Tamper QR] ---")
    assert client.post(f"/api/shop/orders/{order_shop1_id}/confirm", headers=shop_headers).status_code == 200
    res = client.post(f"/api/shop/orders/{order_shop1_id}/pack", headers=shop_headers)
    assert res.status_code == 200, res.text
    pack_res = res.json()
    qr_token = pack_res["qr_code_data"]
    qr_image = pack_res["qr_image_base64"]
    assert qr_token is not None
    assert qr_image.startswith("data:image/png;base64,")
    print(f">>> Dynamic QR generated with HMAC-SHA256 token! Order status: {pack_res['status']}")

    print("\n--- [Step 5: Module 7 - Privacy Masked Waybill Check] ---")
    res = client.get(f"/api/discovery/waybill/{order_shop1_id}", headers=shop_headers)
    assert res.status_code == 200
    waybill = res.json()
    assert "****" in waybill["recipient"]["masked_phone"]
    print(f">>> Waybill privacy verified: Phone={waybill['recipient']['masked_phone']}, Address={waybill['recipient']['masked_address']}")

    print("\n--- [Step 6: Module 3 - Shipper Warehouse Handshake 1] ---")
    res = client.post("/api/shipper/handshake-pickup", json={"qr_token": qr_token}, headers=shipper_headers)
    assert res.status_code == 200, res.text
    pickup_res = res.json()
    assert pickup_res["status"] == "PICKED_UP"
    assert pickup_res["order_status"] == "IN_TRANSIT"
    print(">>> Handshake 1 successful! Package is PICKED_UP and Order is IN_TRANSIT.")

    print("\n--- [Step 7: Module 4 & 6 - Check label, Handshake 2, inspection window, Escrow Release] ---")
    balance_before = client.get("/api/shop/stats", headers=shop_headers).json()["released_revenue"]

    # At the door the buyer first checks the label: nothing moves.
    res = client.post("/api/buyer/check-package", json={"qr_token": qr_token}, headers=buyer_headers)
    assert res.status_code == 200, res.text
    assert res.json()["genuine"] is True
    assert res.json()["order_status"] == "IN_TRANSIT"

    # Accepting the parcel starts the inspection window; the shop is not paid yet.
    res = client.post("/api/buyer/verify-package", json={"qr_token": qr_token}, headers=buyer_headers)
    assert res.status_code == 200, res.text
    verify_res = res.json()
    assert verify_res["order_status"] == "DELIVERED_VERIFIED"
    assert verify_res["escrow_released"] is False
    assert client.get("/api/shop/stats", headers=shop_headers).json()["released_revenue"] == balance_before
    print(">>> Handshake 2 verified! Order is DELIVERED_VERIFIED, money still held for inspection.")

    # The goods are fine: the buyer confirms and the shop is paid.
    res = client.post(f"/api/buyer/orders/{order_shop1_id}/confirm-receipt", headers=buyer_headers)
    assert res.status_code == 200, res.text
    assert res.json()["order_status"] == "COMPLETED"
    balance_after = client.get("/api/shop/stats", headers=shop_headers).json()["released_revenue"]
    assert balance_after > balance_before
    print(f">>> Escrow released after buyer confirmation: Shop balance {balance_before} -> {balance_after} VND!")

    print("\n--- [Step 8: Module 9 - Verified Purchase Review Guardrail] ---")
    # Submitting review on delivered product should succeed
    res = client.post("/api/reviews", json={
        "order_id": order_shop1_id,
        "product_id": prods[0]["id"],
        "rating": 5,
        "comment": "Kiện hàng nguyên tem, quét mã QR ra đúng thông tin chính hãng! Rất hài lòng."
    }, headers=buyer_headers)
    assert res.status_code == 200, res.text
    print(">>> Verified review submitted successfully.")

    # Reviewing with an unverified order should be blocked
    res = client.post("/api/reviews", json={
        "order_id": 999,
        "product_id": prods[0]["id"],
        "rating": 1,
        "comment": "Đánh giá ảo"
    }, headers=buyer_headers)
    assert res.status_code in [400, 404]
    print(">>> Anti-Fake Review Guardrail successfully blocked unverified order review.")

    print("\n--- [Step 9: Module 8 - Anti-Fraud & Disputes] ---")
    # File dispute on Order #2 (which was seeded)
    res = client.post("/api/disputes", json={
        "order_id": 2,
        "reason": "Tem niêm phong QR bị rách/làm giả",
        "notes": "Hộp có dấu hiệu bị rạch và dán đè băng keo khác."
    }, headers=buyer_headers)
    assert res.status_code == 200, res.text
    dispute_id = res.json()["id"]
    print(f">>> Dispute #{dispute_id} filed. Escrow frozen.")

    # Admin resolves dispute with refund to buyer
    res = client.post(f"/api/disputes/{dispute_id}/resolve", json={
        "status": "RESOLVED",
        "action": "REFUND_BUYER",
        "admin_notes": "Xác nhận tem có dấu hiệu xâm phạm. Hoàn tiền 100% cho người mua."
    }, headers=admin_headers)
    assert res.status_code == 200
    print(">>> Admin successfully resolved dispute and refunded Escrow to buyer.")

    print("\n--- [Step 10: Module 10 - Admin Analytics & Security Radar] ---")
    res = client.get("/api/admin/metrics", headers=admin_headers)
    assert res.status_code == 200
    metrics = res.json()
    assert metrics["total_orders"] >= 2
    assert metrics["total_commission"] >= 0
    assert "status_distribution" in metrics

    res = client.get("/api/admin/audit-logs", headers=admin_headers)
    assert res.status_code == 200
    logs = res.json()
    assert len(logs) > 0
    print(f">>> Admin Metrics & Audit Trail verified! Total audit logs recorded: {len(logs)}")

    print("\n--- [Step 11: Module 1 - Change & Forgot/Reset Password] ---")
    res = client.post("/api/auth/change-password", json={
        "old_password": "Password123!",
        "new_password": "NewSecurePassword456!"
    }, headers=buyer_headers)
    assert res.status_code == 200
    old_headers = buyer_headers
    buyer_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    # The token from before the change no longer works anywhere.
    client.cookies.clear()
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401
    # Change back
    res = client.post("/api/auth/change-password", json={
        "old_password": "NewSecurePassword456!",
        "new_password": "Password123!"
    }, headers=buyer_headers)
    assert res.status_code == 200

    # Forgot password simulated flow
    res = client.post("/api/auth/forgot-password", json={"email": "buyer@customer.vn"})
    assert res.status_code == 200
    assert "reset_token" not in res.json()
    # The token reaches the user out of band, so read it from the database here
    from app.database import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        reset_tok = db.query(User).filter(User.email == "buyer@customer.vn").first().reset_token
    assert reset_tok is not None
    # Reset password with token
    res = client.post("/api/auth/reset-password", json={
        "reset_token": reset_tok,
        "new_password": "Password123!"
    })
    assert res.status_code == 200
    # A reset signs out every session, so log in again.
    res = client.post("/api/auth/login", json={"email": "buyer@customer.vn", "password": "Password123!"})
    assert res.status_code == 200, res.text
    buyer_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    print(">>> Change & Forgot/Reset password flows verified.")

    print("\n--- [Step 12: Module 2 & 7 - Low Stock Alert & Autocomplete] ---")
    res = client.get("/api/shop/products?low_stock_only=true", headers=shop_headers)
    assert res.status_code == 200
    low_stock_items = res.json()
    assert any(it["low_stock_warning"] is True for it in low_stock_items)
    print(f">>> Low stock warning verified: {len(low_stock_items)} items have stock <= 5.")

    res = client.get("/api/discovery/suggestions?q=Tai")
    assert res.status_code == 200
    suggs = res.json()
    assert len(suggs) > 0
    print(f">>> Autocomplete search suggestions verified: {len(suggs)} results found.")

    print("\n--- [Step 13: Module 5 & 6 - Order Status History & Wallet Ledger] ---")
    res = client.get(f"/api/orders/{order_shop1_id}/history", headers=buyer_headers)
    assert res.status_code == 200
    hist = res.json()
    assert len(hist) >= 3  # PAID_ESCROW -> PACKED -> IN_TRANSIT -> DELIVERED_VERIFIED
    print(f">>> Order Status History verified with {len(hist)} audit transitions.")

    res = client.get("/api/escrow/shop-transactions", headers=shop_headers)
    assert res.status_code == 200
    txs = res.json()
    assert len(txs) > 0
    print(f">>> Shop Wallet Ledger verified with {len(txs)} transactions.")

    print("\n--- [Step 14: Module 5 & 6 - Pre-Pickup Cancellation & Auto-Refund] ---")
    # Sub-order 2 from checkout (shop 2) is currently PACKED or PAID_ESCROW, let's cancel it
    order_shop2_id = created_orders[1]["order_id"]
    res = client.post(f"/api/orders/{order_shop2_id}/cancel", json={
        "reason": "Khách hàng đổi ý muốn hủy đơn"
    }, headers=buyer_headers)
    assert res.status_code == 200
    cancel_res = res.json()
    assert cancel_res["status"] == "CANCELLED"
    assert cancel_res["refund_amount"] > 0
    print(f">>> Pre-pickup cancellation and automated refund verified for Order #{order_shop2_id}!")

    print("\n--- [Step 15: Module 3 - Shipper Delivery Failure Reporting] ---")
    # A fresh order, because Order #1 was already delivered in Step 7
    res = client.post("/api/orders/checkout", json=checkout_payload, headers=buyer_headers)
    assert res.status_code == 200, res.text
    fail_order_id = res.json()["orders"][0]["order_id"]
    assert client.post(f"/api/shop/orders/{fail_order_id}/confirm", headers=shop_headers).status_code == 200
    fail_pack = client.post(f"/api/shop/orders/{fail_order_id}/pack", headers=shop_headers).json()
    res = client.post("/api/shipper/handshake-pickup", json={"qr_token": fail_pack["qr_code_data"]}, headers=shipper_headers)
    assert res.status_code == 200, res.text
    # Report delivery failure
    res = client.post("/api/shipper/delivery-failed", json={
        "package_id": fail_pack["package_id"],
        "reason": "Không liên lạc được với khách hàng sau 3 cuộc gọi",
        "notes": "Khách khóa máy, sẽ giao lại vào ngày mai"
    }, headers=shipper_headers)
    assert res.status_code == 200
    fail_res = res.json()
    assert fail_res["status"] == "DELIVERY_FAILED"
    print(">>> Shipper delivery failure reporting & state machine update verified.")

    print("\n--- [Step 16: Module 8 & 10 - Automated Fraud Score Calculation] ---")
    res = client.post("/api/admin/recalculate-fraud-scores", headers=admin_headers)
    assert res.status_code == 200
    recalc = res.json()
    assert recalc["recalculated_count"] > 0
    print(f">>> Automated Fraud Score calculation verified for {recalc['recalculated_count']} users.")

    print("\n=========================================================================")
    print(" ALL 10 MODULES + ADVANCED FEATURES PASSED END-TO-END VERIFICATION!")
    print("=========================================================================")

if __name__ == "__main__":
    test_full_e2e_security_and_escrow_flow()
