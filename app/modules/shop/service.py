import datetime
import json
from sqlalchemy import func
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import (
    Shop, Product, Order, OrderItem, OrderStatus, Package, PackageStatus, AuditLog, User,
    OrderStatusHistory, EscrowWallet, EscrowStatus,
)
from app.modules.order.service import begin_order_write
from app.security import generate_package_token

UNPACKED = (OrderStatus.PENDING, OrderStatus.PAID_ESCROW)


def order_groups():
    return {
        "awaiting_confirmation": Order.status.in_(UNPACKED) & Order.confirmed_at.is_(None),
        "awaiting_packing": Order.status.in_(UNPACKED) & Order.confirmed_at.is_not(None),
        "shipping": Order.status.in_((OrderStatus.PACKED, OrderStatus.IN_TRANSIT, OrderStatus.DELIVERED_VERIFIED)),
        "completed": Order.status == OrderStatus.COMPLETED,
        "cancelled": Order.status.in_((OrderStatus.CANCELLED, OrderStatus.DELIVERY_FAILED, OrderStatus.DISPUTED)),
    }

def get_or_create_shop_for_user(db: Session, user: User) -> Shop:
    shop = db.query(Shop).filter(Shop.owner_id == user.id).first()
    if not shop:
        import secrets
        shop = Shop(
            owner_id=user.id,
            shop_name=f"Shop {user.full_name}",
            address="Hà Nội, Việt Nam",
            latitude=21.0285,
            longitude=105.8542,
            commission_rate=0.05,
            wallet_balance=0.0,
            shop_secret=secrets.token_hex(32)
        )
        db.add(shop)
        db.commit()
        db.refresh(shop)
    return shop

def lock_shop_order(db: Session, shop: Shop, order_id: int):
    begin_order_write(db)
    order = db.query(Order).filter(Order.id == order_id, Order.shop_id == shop.id).with_for_update().first()
    if not order:
        raise HTTPException(404, "Không tìm thấy đơn hàng của gian hàng.")
    return order


def confirm_shop_order(db: Session, shop: Shop, order_id: int, *, confirmed_at: datetime.datetime | None = None):
    order = lock_shop_order(db, shop, order_id)
    if order.status not in UNPACKED:
        raise HTTPException(409, "Đơn hàng không còn chờ xác nhận.")
    if order.confirmed_at is None:
        order.confirmed_at = confirmed_at or datetime.datetime.utcnow()
        db.add(OrderStatusHistory(
            order_id=order.id, old_status=order.status, new_status=order.status,
            changed_by_user_id=shop.owner_id, notes="Gian hàng đã xác nhận đơn hàng.",
        ))
        db.add(AuditLog(event_type="ORDER_CONFIRMED", order_id=order.id, user_id=shop.owner_id))
        db.commit()
    return {"order_id": order.id, "status": order.status, "confirmed_at": order.confirmed_at}


def pack_order_and_generate_qr(db: Session, shop: Shop, order_id: int):
    order = lock_shop_order(db, shop, order_id)
    existing_package = db.query(Package).filter(Package.order_id == order.id).first()
    if order.status == OrderStatus.PACKED and existing_package:
        return existing_package, order
    if order.status not in UNPACKED or order.confirmed_at is None:
        raise HTTPException(409, "Chỉ có thể đóng gói đơn hàng đã xác nhận và đang chờ đóng gói.")

    # Generate HMAC-SHA256 Token & dynamic QR Code
    token_str, salt, sig, qr_base64 = generate_package_token(
        order_id=order.id,
        shop_id=shop.id,
        shop_secret=shop.shop_secret
    )

    package = Package(
        order_id=order.id,
        shop_id=shop.id,
        package_token_hash=sig,
        salt=salt,
        qr_code_data=token_str,
        qr_image_base64=qr_base64,
        status=PackageStatus.CREATED
    )
    db.add(package)
    db.flush()
    
    # Update order state machine to PACKED
    old_status = order.status
    order.status = OrderStatus.PACKED

    # Record OrderStatusHistory
    history = OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.PACKED,
        changed_by_user_id=shop.owner_id,
        notes="Shop đã đóng gói kiện hàng và dán tem QR niêm phong HMAC-SHA256"
    )
    db.add(history)
    
    # Immutable audit log
    audit = AuditLog(
        event_type="TOKEN_GENERATED",
        order_id=order.id,
        package_id=package.id,
        user_id=shop.owner_id,
        details=json.dumps({
            "action": "Generated Anti-Tamper Packaging QR",
            "salt": salt,
            "signature_prefix": sig[:12] + "...",
            "shop_name": shop.shop_name
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(package)
    db.refresh(order)
    return package, order


def seller_stats(db: Session, shop_id: int):
    orders = db.query(Order).filter(Order.shop_id == shop_id)
    status_counts = dict(orders.with_entities(Order.status, func.count(Order.id)).group_by(Order.status))
    escrows = db.query(EscrowWallet).filter(EscrowWallet.shop_id == shop_id)
    released = escrows.filter(EscrowWallet.status == EscrowStatus.RELEASED).with_entities(
        func.coalesce(func.sum(EscrowWallet.net_payout), 0)
    ).scalar()
    held = escrows.filter(EscrowWallet.status.in_((EscrowStatus.HELD, EscrowStatus.DISPUTED))).with_entities(
        func.coalesce(func.sum(EscrowWallet.amount), 0)
    ).scalar()
    units = func.sum(OrderItem.quantity).label("quantity")
    top = orders.join(OrderItem).join(Product).filter(Order.status == OrderStatus.COMPLETED).with_entities(
        Product.id, Product.name, units
    ).group_by(Product.id, Product.name).order_by(units.desc(), Product.id).limit(5)

    # Orders are stored in UTC. Group by calendar day in Vietnam.
    offset = datetime.timedelta(hours=7)
    first_day = (datetime.datetime.utcnow() + offset).date() - datetime.timedelta(days=6)
    daily = {first_day + datetime.timedelta(days=i): 0 for i in range(7)}
    start = datetime.datetime.combine(first_day, datetime.time.min) - offset
    for (created_at,) in orders.filter(Order.created_at >= start).with_entities(Order.created_at):
        day = (created_at + offset).date()
        if day in daily:
            daily[day] += 1
    return {
        "released_revenue": round(released, 2),
        "held_escrow": round(held, 2),
        "order_counts": status_counts,
        "order_groups": {name: orders.filter(condition).count() for name, condition in order_groups().items()},
        "top_products": [{"product_id": row.id, "name": row.name, "quantity": row.quantity} for row in top],
        "orders_last_7_days": [{"date": day, "count": count} for day, count in daily.items()],
    }
