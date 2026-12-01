"""Add demo accounts, catalog entries and order histories to an initialized database."""

import json
import random
import secrets
from contextlib import ExitStack
from datetime import datetime, timedelta

from sqlalchemy import event
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from app.catalog import (
    EXTRA_SHOP_LIMIT, SHOP_SPECIALTIES, extra_shop_catalog, load_catalog,
    product_fields, product_images,
)
from app.config import settings
from app.database import SessionLocal
from app.demo_features import seed_demo_features
from app.models import (
    AuditLog, Dispute, Order, OrderStatus, OrderStatusHistory, Package, PaymentMethod,
    Product, Review, Shop, User, UserRole,
)
from app.modules.buyer.service import confirm_receipt, process_buyer_verification
from app.modules.dispute.service import file_dispute, resolve_dispute
from app.modules.order.service import cancel_order_and_refund, process_checkout
from app.modules.shipper.service import process_shipper_pickup, report_delivery_failed
from app.modules.shop.service import confirm_shop_order, pack_order_and_generate_qr
from app.schemas import CartItemInput, CheckoutRequest, DisputeCreate, DisputeResolveRequest
from app.security import hash_password


MARKER_EMAIL = "buyer2@customer.vn"
PASSWORD = "Password123!"

SHOP_DATA = (
    ("shop9@langsonmart.vn", "Hoàng Thị Bích Ngọc", "Kỳ Lừa Gia Dụng",
     "28 Trần Đăng Ninh, phường Tam Thanh, Lạng Sơn", 21.8536, 106.7579),
    ("shop10@thienanstore.vn", "Nguyễn Phúc Minh Anh", "Thiên Ấn Lifestyle",
     "42 Quang Trung, phường Cẩm Thành, Quảng Ngãi", 15.1202, 108.7920),
    ("shop11@nhatrangshop.vn", "Trần Quốc Hải", "Nha Trang Select",
     "75 Lê Thành Phương, phường Nha Trang, Khánh Hòa", 12.2496, 109.1908),
    ("shop12@daklakmart.vn", "Y Hưng Niê", "Cao Nguyên Tiện Ích",
     "19 Nguyễn Tất Thành, phường Buôn Ma Thuột, Đắk Lắk", 12.6815, 108.0457),
)

BUYER_DATA = (
    ("Nguyễn Thị Lan Anh", "18 Duy Tân, Cầu Giấy, Hà Nội", 21.0308, 105.7826),
    ("Trần Minh Khang", "24 Hùng Vương, phường Thuận Hóa, Huế", 16.4650, 107.5944),
    ("Lê Hoàng Yến", "36 Lê Thánh Tôn, phường Nha Trang, Khánh Hòa", 12.2460, 109.1918),
    ("Phạm Đức Long", "57 Nguyễn Văn Cừ, phường Ninh Kiều, Cần Thơ", 10.0356, 105.7663),
    ("Võ Ngọc Mai", "62 Lý Tự Trọng, phường Sài Gòn, TP. Hồ Chí Minh", 10.7785, 106.6982),
)

ORDER_COUNTS = (
    (OrderStatus.PENDING, 3),
    (OrderStatus.PAID_ESCROW, 3),
    (OrderStatus.PACKED, 4),
    (OrderStatus.IN_TRANSIT, 4),
    ("inspection_due", 4),
    (OrderStatus.DELIVERED_VERIFIED, 4),
    (OrderStatus.COMPLETED, 6),
    (OrderStatus.DELIVERY_FAILED, 3),
    (OrderStatus.DISPUTED, 3),
    (OrderStatus.CANCELLED, 3),
    ("REJECT_DISPUTE", 2),
    ("REFUND_BUYER", 1),
)
DISPUTE_OUTCOMES = {OrderStatus.DISPUTED, "REJECT_DISPUTE", "REFUND_BUYER"}


def _demo_user(db, email, name, role, created_at, phone):
    # Leave any existing account with a colliding email out of the demo.
    local, domain = email.split("@")
    suffix = 1
    while email != MARKER_EMAIL and db.query(User.id).filter_by(email=email).first():
        email = f"{local}.demo{suffix}@{domain}"
        suffix += 1
    user = User(email=email, full_name=name, role=role, phone=phone,
                password_hash=hash_password(PASSWORD), created_at=created_at)
    db.add(user)
    db.flush()
    return user


def _add_catalog(db, shops):
    catalog = load_catalog()
    used_names, used_images = set(), set()
    for name, images in db.query(Product.name, Product.images):
        used_names.add(name.casefold())
        used_images.update(product_images(images))
    available = {
        entry["name"]: entry for entry in catalog
        if entry["name"].casefold() not in used_names and used_images.isdisjoint(entry["images"])
    }
    reserved = extra_shop_catalog(catalog)
    selections = {shop: [] for shop in shops}
    for shop, entries in selections.items():
        for entry in reserved[shop.shop_name]:
            if entry["name"] in available:
                entries.append(available.pop(entry["name"]))

    # Older or partially populated databases may have used some reserved entries.
    while available and any(len(entries) < EXTRA_SHOP_LIMIT for entries in selections.values()):
        for shop, entries in selections.items():
            if len(entries) >= EXTRA_SHOP_LIMIT or not available:
                continue
            specialties = SHOP_SPECIALTIES[shop.shop_name]
            entry = min(available.values(), key=lambda item: (
                specialties.index(item["category"]) if item["category"] in specialties else len(specialties)
            ))
            entries.append(available.pop(entry["name"]))

    products = [Product(**product_fields(entry, shop.id))
                for shop, entries in selections.items() for entry in entries]
    db.add_all(products)
    db.flush()
    return len(products)


def _date_new_events(db, flush_context, instances):
    """Backdate new service events at insert time, including append-only audit rows."""
    timestamp = db.info["demo_event_time"]
    for row in db.new:
        if isinstance(row, (Order, Package, Dispute, OrderStatusHistory, AuditLog)):
            row.created_at = timestamp
        if isinstance(row, AuditLog) and row.event_type in {"HANDSHAKE_PICKUP", "HANDSHAKE_DELIVERY"}:
            details = json.loads(row.details)
            if row.event_type == "HANDSHAKE_PICKUP":
                details["timestamp"] = timestamp.isoformat()
            else:
                details["release_at"] = (timestamp + timedelta(days=settings.INSPECTION_DAYS)).isoformat()
            row.details = json.dumps(details)


def _available_products(db, shop):
    return db.query(Product.id).filter(
        Product.shop_id == shop.id, Product.price > 0, Product.stock_quantity >= 3, ~Product.variants.any(),
    )


def _seed_order(db, buyer, destination, shop, shipper, admin, outcome, now, index, rng):
    address, latitude, longitude = destination
    if outcome == OrderStatus.PENDING:
        payment = PaymentMethod.COD
    elif outcome == OrderStatus.PAID_ESCROW:
        payment = PaymentMethod.WALLET_ESCROW
    else:
        payment = (PaymentMethod.COD, PaymentMethod.WALLET_ESCROW,
                   PaymentMethod.VNPAY_ESCROW, PaymentMethod.MOMO_ESCROW)[index % 4]

    product_ids = [product_id for (product_id,) in _available_products(db, shop).order_by(Product.id)]
    items = [CartItemInput(product_id=product_id, quantity=rng.randint(1, 2))
             for product_id in rng.sample(product_ids, min(len(product_ids), rng.randint(1, 3)))]

    inspection = timedelta(days=settings.INSPECTION_DAYS)
    if outcome == "inspection_due":
        age = min(inspection + timedelta(days=rng.randint(1, 5)), timedelta(days=57))
    elif outcome in (OrderStatus.DELIVERED_VERIFIED, OrderStatus.DISPUTED):
        age = min(timedelta(hours=rng.randint(4, 18)), inspection / 2)
    elif outcome in (OrderStatus.PENDING, OrderStatus.PAID_ESCROW, OrderStatus.PACKED, OrderStatus.IN_TRANSIT):
        age = timedelta(hours=rng.randint(2, 24))
    else:
        age = timedelta(days=rng.randint(6, 57), hours=rng.randint(0, 12))

    verified_at = now - age
    created_at = verified_at - timedelta(days=2)
    db.info["demo_event_time"] = created_at
    checkout = process_checkout(db, buyer, CheckoutRequest(
        items=items, shipping_address=address, phone=buyer.phone, payment_method=payment,
        buyer_latitude=latitude, buyer_longitude=longitude,
    ))
    order = db.get(Order, checkout[0]["order_id"])
    if outcome in (OrderStatus.PENDING, OrderStatus.PAID_ESCROW):
        return

    db.info["demo_event_time"] = created_at + timedelta(hours=1)
    confirm_shop_order(db, shop, order.id, confirmed_at=db.info["demo_event_time"])
    db.info["demo_event_time"] = created_at + timedelta(hours=2)
    package, _ = pack_order_and_generate_qr(db, shop, order.id)
    if outcome == OrderStatus.PACKED:
        return
    if outcome == OrderStatus.CANCELLED:
        db.info["demo_event_time"] += timedelta(hours=1)
        cancel_order_and_refund(db, order.id, buyer, "Người mua muốn đổi địa chỉ nhận hàng")
        return

    db.info["demo_event_time"] = created_at + timedelta(hours=6)
    process_shipper_pickup(db, shipper, package.qr_code_data)
    if outcome == OrderStatus.IN_TRANSIT:
        return

    db.info["demo_event_time"] = verified_at
    if outcome == OrderStatus.DELIVERY_FAILED:
        report_delivery_failed(db, shipper, package.id, "Không liên hệ được người nhận",
                               "Đã gọi hai lần và nhắn lịch giao lại.")
        return

    process_buyer_verification(db, buyer, package.qr_code_data)
    package.verified_at = verified_at
    order.escrow.release_at = verified_at + inspection
    if outcome in (OrderStatus.DELIVERED_VERIFIED, "inspection_due"):
        return

    db.info["demo_event_time"] = min(verified_at + timedelta(hours=1), now)
    if outcome in DISPUTE_OUTCOMES:
        dispute = file_dispute(db, buyer, DisputeCreate(
            order_id=order.id, reason="Sản phẩm có dấu hiệu khác mô tả",
            notes="Tôi phát hiện vấn đề khi kiểm tra hàng sau khi mở kiện.",
        ))
        if outcome != OrderStatus.DISPUTED:
            db.info["demo_event_time"] = verified_at + timedelta(hours=6)
            resolve_dispute(db, dispute.id, admin, DisputeResolveRequest(
                action=outcome, admin_notes=("Đã đối chiếu mẫu hàng và xác nhận giao nhầm."
                                             if outcome == "REFUND_BUYER"
                                             else "Đã đối chiếu ảnh đóng gói và xác nhận đúng mẫu."),
            ))
            dispute.resolved_at = db.info["demo_event_time"]
    else:
        confirm_receipt(db, buyer, order.id)
        rating, comment = rng.choice((
            (5, "Hàng đúng mô tả, đóng gói chắc chắn. Mình sẽ ủng hộ shop lần sau."),
            (5, "Giao đúng hẹn, kiểm tra hàng xong mới xác nhận nên rất yên tâm."),
            (4, "Sản phẩm dùng tốt, hộp hơi móp nhưng hàng bên trong nguyên vẹn."),
        ))
        db.add(Review(product_id=items[0].product_id, buyer_id=buyer.id, order_id=order.id,
                      rating=rating, comment=comment, is_verified_purchase=True,
                      created_at=db.info["demo_event_time"] + timedelta(minutes=30)))


def seed_extra(db_session_factory=SessionLocal):
    """Load the demo once. Return counts, or None if the marker already exists."""
    now = datetime.utcnow()
    account_date = now - timedelta(days=60)
    rng = random.Random(2026)
    try:
        with db_session_factory() as db, ExitStack() as transaction:
            bind = db.get_bind()
            connection = bind if isinstance(bind, Connection) else transaction.enter_context(bind.connect())
            if connection.in_transaction():
                # A SQLite savepoint needs a physical outer transaction even if
                # the caller has only executed reads on its connection so far.
                if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
                    connection.exec_driver_sql("BEGIN")
                transaction.enter_context(connection.begin_nested())
            else:
                transaction.enter_context(connection.begin())
            # The services can commit and refresh as usual. Only the outer transaction
            # commits to the database, so the marker and all demo data appear together.
            db.bind = connection
            db.join_transaction_mode = "rollback_only"
            if db.query(User.id).filter_by(email=MARKER_EMAIL).first():
                return None

            buyers = [_demo_user(db, f"buyer{number}@customer.vn", data[0], UserRole.BUYER,
                                 account_date, f"091620100{number}")
                      for number, data in enumerate(BUYER_DATA, start=2)]
            shippers = [
                _demo_user(db, "shipper2@fastship.vn", "Trần Văn Hậu", UserRole.SHIPPER,
                           account_date, "0936401002"),
                _demo_user(db, "shipper3@fastship.vn", "Đoàn Thị Thảo", UserRole.SHIPPER,
                           account_date, "0936401003"),
            ]
            admin = db.query(User).filter_by(role=UserRole.ADMIN).order_by(User.id).first()
            if admin is None:
                # A null actor records a system event when there is no admin account.
                admin = User(role=UserRole.ADMIN)

            old_shops = db.query(Shop).join(Product).filter(
                Product.price > 0, Product.stock_quantity >= 3, Shop.shop_secret != "",
            ).distinct().order_by(Shop.id).all()
            new_shops = []
            for number, (email, name, shop_name, address, lat, lon) in enumerate(SHOP_DATA, start=9):
                owner = _demo_user(db, email, name, UserRole.SHOP, account_date, f"09054310{number:02d}")
                shop = Shop(owner=owner, shop_name=shop_name, address=address, latitude=lat,
                            longitude=lon, shop_secret=secrets.token_hex(32))
                new_shops.append(shop)
                db.add(shop)
            db.flush()
            product_count = _add_catalog(db, new_shops)
            stocked_new_shops = [shop for shop in new_shops if _available_products(db, shop).first()]

            event.listen(db, "before_flush", _date_new_events)
            order_count = 0
            old_shop_index = new_shop_index = 0
            for outcome, count in ORDER_COUNTS:
                for _ in range(count):
                    buyer_index = order_count % len(buyers)
                    shop = None
                    if old_shops and order_count % 2 == 0 and outcome not in DISPUTE_OUTCOMES:
                        shop = old_shops[old_shop_index % len(old_shops)]
                        old_shop_index += 1
                    if shop is None or not _available_products(db, shop).first():
                        candidates = stocked_new_shops or old_shops
                        if not candidates:
                            continue
                        shop = candidates[new_shop_index % len(candidates)]
                        new_shop_index += 1
                    _seed_order(db, buyers[buyer_index], BUYER_DATA[buyer_index][1:], shop,
                                shippers[order_count % len(shippers)], admin, outcome, now, order_count, rng)
                    db.flush()
                    order_count += 1
            event.remove(db, "before_flush", _date_new_events)
            db.info.pop("demo_event_time", None)
            seed_demo_features(db)
            db.commit()
            return {"accounts": len(buyers) + len(shippers) + len(new_shops), "shops": len(new_shops),
                    "products": product_count, "orders": order_count}
    except IntegrityError:
        # A concurrent run can win the unique-email race at marker insertion.
        with db_session_factory() as db:
            if db.query(User.id).filter_by(email=MARKER_EMAIL).first():
                return None
        raise


if __name__ == "__main__":
    summary = seed_extra()
    if summary is None:
        print(f"Extra demo data skipped: {MARKER_EMAIL} already exists.")
    else:
        print("Extra demo data added: " + ", ".join(f"{count} {name}" for name, count in summary.items()) + ".")
