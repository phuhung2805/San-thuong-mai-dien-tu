"""
Measures API response times against a running server on a seeded database.

    python tests/perf_measure.py http://127.0.0.1:8000

Not collected by pytest. The figures in the report come from this script.
"""
import json
import platform
import statistics
import sys
import time

import httpx

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
REQUESTS = 100


def login(client, email):
    res = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    res.raise_for_status()
    client.cookies.clear()
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def timed(call, repeat=REQUESTS):
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        res = call()
        samples.append((time.perf_counter() - start) * 1000)
        res.raise_for_status()
    samples.sort()
    return {
        "requests": repeat,
        "median_ms": round(statistics.median(samples), 1),
        "p95_ms": round(samples[int(len(samples) * 0.95) - 1], 1),
        "max_ms": round(samples[-1], 1),
    }


def main():
    results = {}
    with httpx.Client(base_url=BASE_URL, timeout=30) as client:
        buyer = login(client, "buyer@customer.vn")
        shop = login(client, "shop1@techstore.vn")
        shipper = login(client, "shipper@fastship.vn")

        products = client.get("/api/shop/products", headers=shop).json()
        product_id = max(products, key=lambda p: p["stock_quantity"])["id"]  # Enough stock for every order below.
        checkout_body = {
            "items": [{"product_id": product_id, "quantity": 1}],
            "shipping_address": "Số 99 Đường Xuân Thủy, Cầu Giấy, Hà Nội",
            "phone": "0912345678",
            "payment_method": "WALLET_ESCROW",
        }

        results["GET /api/products/{id} (chi tiết)"] = timed(lambda: client.get(f"/api/products/{product_id}"))
        results["GET /api/discovery/products (trang 30 sản phẩm)"] = timed(
            lambda: client.get("/api/discovery/products?page=1&limit=30&sort_by=sold_desc"), repeat=30)
        results["GET /api/discovery/products?q=dien thoai (tìm không dấu)"] = timed(
            lambda: client.get("/api/discovery/products?q=dien%20thoai&page=1&limit=30"), repeat=30)
        results["POST /api/orders/shipping-quote"] = timed(
            lambda: client.post("/api/orders/shipping-quote", json={"product_ids": [product_id]}))
        results["POST /api/auth/login (bcrypt)"] = timed(
            lambda: client.post("/api/auth/login", json={"email": "buyer@customer.vn", "password": "Password123!"}),
            repeat=20)
        client.cookies.clear()

        # Each scan needs its own parcel, so create them first and time only the scan.
        rounds = 30
        tokens, order_ids = [], []
        for _ in range(rounds):
            res = client.post("/api/orders/checkout", json=checkout_body, headers=buyer)
            res.raise_for_status()
            order_id = res.json()["orders"][0]["order_id"]
            client.post(f"/api/shop/orders/{order_id}/confirm", headers=shop).raise_for_status()
            token = client.post(f"/api/shop/orders/{order_id}/pack", headers=shop).json()["qr_code_data"]
            client.post("/api/shipper/handshake-pickup", json={"qr_token": token}, headers=shipper).raise_for_status()
            tokens.append(token)
            order_ids.append(order_id)

        checking = iter(tokens)
        results["POST /api/buyer/check-package (kiểm tra tem)"] = timed(
            lambda: client.post("/api/buyer/check-package", json={"qr_token": next(checking)}, headers=buyer),
            repeat=rounds)
        pending = iter(tokens)
        results["POST /api/buyer/verify-package (quét tem nhận kiện)"] = timed(
            lambda: client.post("/api/buyer/verify-package", json={"qr_token": next(pending)}, headers=buyer),
            repeat=rounds)
        confirming = iter(order_ids)
        results["POST /api/buyer/orders/{id}/confirm-receipt (xác nhận + giải ngân)"] = timed(
            lambda: client.post(f"/api/buyer/orders/{next(confirming)}/confirm-receipt", headers=buyer),
            repeat=rounds)

    print(json.dumps({"machine": platform.platform(), "python": platform.python_version(), "results": results},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
