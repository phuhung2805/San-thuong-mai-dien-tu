import math
import json
from collections import defaultdict
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import (
    Product, Order, OrderItem, Shop, User, EscrowWallet, OrderStatus,
    EscrowStatus, AuditLog, PaymentMethod, OrderStatusHistory, Package, PackageStatus,
    ProductVariant, VoucherUsageOrder, ShopStatus,
)
from app.config import settings
from app.schemas import CheckoutRequest, ShippingQuoteRequest
from app.modules.discovery.privacy import mask_phone_number, mask_street_address
from app.modules.discovery.availability import public_products
from app.modules.order.vouchers import claim_voucher, merchandise_totals, plan_discounts, release_order_vouchers

def calculate_haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great circle distance in kilometers between two points on Earth.
    """
    R = 6371.0  # Earth radius in kilometers
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(R * c, 2)

def calculate_shipping_fee(distance_km: float) -> float:
    fee = settings.DEFAULT_SHIPPING_BASE_FEE + max(0.0, distance_km) * settings.SHIPPING_PER_KM
    return round(min(fee, settings.MAX_SHIPPING_FEE), -2)  # Rounded to the nearest 100 VND

def distance_to_shop(shop: Shop, buyer_latitude: float, buyer_longitude: float) -> float:
    return calculate_haversine_distance(
        shop.latitude or 21.0285, shop.longitude or 105.8542,
        buyer_latitude or 21.0300, buyer_longitude or 105.8500
    )

def quote_shipping(db: Session, req: ShippingQuoteRequest) -> list:
    """The fee per shop that checkout will charge for these products."""
    shops = db.query(Shop).join(Product, Product.shop_id == Shop.id).filter(
        Product.id.in_(req.product_ids), Product.is_visible.is_(True), Shop.status == ShopStatus.ACTIVE
    ).distinct().all()
    quotes = []
    for shop in shops:
        distance_km = distance_to_shop(shop, req.buyer_latitude, req.buyer_longitude)
        quotes.append({
            "shop_id": shop.id,
            "distance_km": distance_km,
            "shipping_fee": calculate_shipping_fee(distance_km)
        })
    return quotes

def begin_order_write(db):
    # SQLite otherwise starts its write transaction at the first INSERT/UPDATE.
    # Lock before calculating prices, inventory and discounts from multiple rows.
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def group_cart_items(db, items):
    if not items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    quantities = defaultdict(int)
    for item in items:
        quantities[item.product_id, item.variant_id] += item.quantity

    products = {product.id: product for product in public_products(db).filter(
        Product.id.in_({product_id for product_id, _ in quantities})
    )}
    items_by_shop = defaultdict(list)
    for (product_id, variant_id), quantity in quantities.items():
        product = products.get(product_id)
        if not product:
            raise HTTPException(status_code=404, detail=f"Product #{product_id} not found")
        variant = next((v for v in product.variants if v.id == variant_id), None)
        if not variant and (variant_id is not None or product.variants):
            raise HTTPException(400, f"Vui lòng chọn phân loại hợp lệ cho '{product.name}'.")
        stock = variant.stock if variant else product.stock_quantity
        if stock < quantity:
            raise HTTPException(status_code=400, detail=f"Sản phẩm '{product.name}' chỉ còn {stock} trong kho")

        items_by_shop[product.shop_id].append({
            "product": product,
            "variant": variant,
            "quantity": quantity,
            "unit_price": variant.price if variant else product.price
        })
    return items_by_shop


def process_checkout(db: Session, buyer: User, req: CheckoutRequest):
    begin_order_write(db)
    product_ids = {item.product_id for item in req.items}
    # Lock in a consistent order so approval, visibility and deletion serialize with checkout.
    db.query(Shop.id).filter(Shop.id.in_(
        db.query(Product.shop_id).filter(Product.id.in_(product_ids))
    )).order_by(Shop.id).with_for_update().all()
    db.query(Product.id).filter(Product.id.in_(product_ids)).order_by(Product.id).with_for_update().all()
    items_by_shop = group_cart_items(db, req.items)
    totals = merchandise_totals(items_by_shop)
    shop_discounts, platform_discounts, vouchers, platform = plan_discounts(db, buyer.id, req, totals)
    platform_usage = claim_voucher(db, platform, buyer.id) if platform else None

    created_orders = []
    masked_phone = mask_phone_number(req.phone or buyer.phone or "0900000000")

    # 2. Iterate each shop to create a distinct sub-order
    for shop_id, shop_items in items_by_shop.items():
        shop = db.query(Shop).filter(Shop.id == shop_id).first()
        if not shop:
            raise HTTPException(404, "Không tìm thấy gian hàng.")

        # Subtotal calculation
        subtotal = float(totals[shop_id])

        # Distance & Shipping Fee calculation
        distance_km = distance_to_shop(shop, req.buyer_latitude, req.buyer_longitude)
        shipping_fee = calculate_shipping_fee(distance_km)
        shop_discount = shop_discounts.get(shop_id, 0)
        platform_discount = platform_discounts[shop_id]
        payout_base = round(subtotal + shipping_fee - shop_discount, 2)
        final_amount = round(payout_base - platform_discount, 2)

        # Initial status based on payment method
        # Online payment is simulated: the gateway QR shown before checkout stands in for a real confirmation.
        is_cod = req.payment_method == PaymentMethod.COD
        initial_status = OrderStatus.PENDING if is_cod else OrderStatus.PAID_ESCROW

        new_order = Order(
            buyer_id=buyer.id,
            shop_id=shop.id,
            total_amount=subtotal,
            shop_discount=shop_discount,
            platform_discount=platform_discount,
            shipping_fee=shipping_fee,
            final_amount=final_amount,
            status=initial_status,
            shipping_address=req.shipping_address,
            buyer_latitude=req.buyer_latitude,
            buyer_longitude=req.buyer_longitude,
            masked_phone=masked_phone,
            payment_method=req.payment_method
        )
        db.add(new_order)
        db.flush()  # To populate new_order.id
        if platform_usage:
            db.add(VoucherUsageOrder(usage_id=platform_usage.id, order_id=new_order.id))
        if shop_id in vouchers:
            usage = claim_voucher(db, vouchers[shop_id], buyer.id)
            db.add(VoucherUsageOrder(usage_id=usage.id, order_id=new_order.id))

        # Add Order Items & decrement stock
        for it in shop_items:
            prod = it["product"]
            # Conditional update: two buyers racing for the last unit cannot both get it.
            variant = it["variant"]
            if variant:
                taken = db.query(ProductVariant).filter(
                    ProductVariant.id == variant.id, ProductVariant.stock >= it["quantity"]
                ).update({ProductVariant.stock: ProductVariant.stock - it["quantity"]}, synchronize_session=False)
            else:
                taken = db.query(Product).filter(
                    Product.id == prod.id, Product.stock_quantity >= it["quantity"], ~Product.variants.any()
                ).update({Product.stock_quantity: Product.stock_quantity - it["quantity"]}, synchronize_session=False)
            if not taken:
                db.rollback()
                raise HTTPException(status_code=409, detail=f"Sản phẩm '{prod.name}' vừa hết hàng, vui lòng thử lại")
            order_item = OrderItem(
                order_id=new_order.id,
                product_id=prod.id,
                variant_id=variant.id if variant else None,
                variant_name=variant.name if variant else None,
                shop_id=shop.id,
                quantity=it["quantity"],
                unit_price=it["unit_price"]
            )
            db.add(order_item)

        # Module 6 Escrow Wallet Creation (Lock funds)
        commission_rate = shop.commission_rate if shop.commission_rate is not None else 0.05
        commission = round(payout_base * commission_rate, 2)
        escrow = EscrowWallet(
            order_id=new_order.id,
            buyer_id=buyer.id,
            shop_id=shop.id,
            amount=final_amount,
            commission_fee=commission,
            net_payout=round(payout_base - commission, 2),
            # A COD order has no money yet: the shipper collects it on delivery.
            status=EscrowStatus.AWAITING_COD if is_cod else EscrowStatus.HELD
        )
        db.add(escrow)

        # Module 5: Order Status History
        history = OrderStatusHistory(
            order_id=new_order.id,
            old_status=None,
            new_status=new_order.status,
            changed_by_user_id=buyer.id,
            notes=(f"Đơn hàng được khởi tạo với hình thức {req.payment_method}. "
                   + ("Tài xế sẽ thu tiền mặt khi giao; sàn giữ khoản này đến khi người mua kiểm tra xong hàng."
                      if is_cod else "Tiền ký quỹ đang được sàn tạm giữ."))
        )
        db.add(history)

        # Audit Log
        audit = AuditLog(
            event_type="ESCROW_LOCKED",
            order_id=new_order.id,
            user_id=buyer.id,
            details=json.dumps({
                "action": "Order created & escrow locked",
                "shop_id": shop.id,
                "amount": final_amount,
                "payment_method": req.payment_method,
                "distance_km": distance_km
            })
        )
        db.add(audit)

        created_orders.append({
            "order_id": new_order.id,
            "shop_id": shop.id,
            "shop_name": shop.shop_name,
            "subtotal": subtotal,
            "shipping_fee": shipping_fee,
            "shop_discount": shop_discount,
            "platform_discount": platform_discount,
            "final_amount": final_amount,
            "status": new_order.status,
            "distance_km": distance_km,
            "item_count": len(shop_items)
        })

    db.commit()
    return created_orders

def restore_order_stock(db, order):
    for item in order.items:
        if item.variant_id is not None:
            db.query(ProductVariant).filter(ProductVariant.id == item.variant_id).update(
                {ProductVariant.stock: ProductVariant.stock + item.quantity}, synchronize_session=False
            )
        else:
            db.query(Product).filter(Product.id == item.product_id).update(
                {Product.stock_quantity: Product.stock_quantity + item.quantity}, synchronize_session=False
            )


def restore_stock_if_unshipped(db: Session, order: Order) -> bool:
    """
    On a refund, puts the goods back on sale if they never left the shop. Does not commit.
    Returns True if stock was restored.
    """
    package = db.query(Package).filter(Package.order_id == order.id).first()
    if package and package.status != PackageStatus.CREATED:
        return False  # Already with a shipper or the buyer: the shop does not have the goods.
    restore_order_stock(db, order)
    release_order_vouchers(db, order.id)
    if package:
        package.status = PackageStatus.CANCELLED
    return True

def cancel_order_and_refund(db: Session, order_id: int, user: User, reason: str = "Khách hàng hủy đơn",
                            *, seller_rejection: bool = False):
    begin_order_write(db)
    query = db.query(Order).filter(Order.id == order_id)
    if seller_rejection:
        query = query.filter(Order.shop.has(Shop.owner_id == user.id))
    order = query.with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")

    if seller_rejection and order.status not in (OrderStatus.PENDING, OrderStatus.PAID_ESCROW):
        raise HTTPException(409, "Chỉ có thể từ chối đơn hàng trước khi đóng gói.")

    # Only buyer or admin or shop can cancel
    if not seller_rejection and user.role != "Admin" and order.buyer_id != user.id and (
        not user.shops or user.shops[0].id != order.shop_id
    ):
        raise HTTPException(status_code=403, detail="Bạn không có quyền hủy đơn hàng này")

    # Check if order has already been picked up by shipper
    if order.status in [OrderStatus.IN_TRANSIT, OrderStatus.DELIVERED_VERIFIED, OrderStatus.COMPLETED]:
        raise HTTPException(
            status_code=400,
            detail="Đơn hàng đang trên đường giao hoặc đã giao thành công, không thể hủy trực tiếp!"
        )

    if order.status == OrderStatus.CANCELLED:
        return {"success": True, "message": "Đơn hàng đã ở trạng thái hủy trước đó"}

    if order.status == OrderStatus.DISPUTED:
        raise HTTPException(status_code=400, detail="Đơn hàng đang khiếu nại, chờ Admin phân xử nên không thể hủy!")

    old_status = order.status
    changed = db.query(Order).filter(Order.id == order.id, Order.status == old_status).update(
        {Order.status: OrderStatus.CANCELLED}, synchronize_session=False
    )
    if not changed:
        raise HTTPException(409, "Trạng thái đơn hàng đã thay đổi.")
    db.refresh(order)
    unshipped = restore_stock_if_unshipped(db, order)
    if not unshipped:
        # Direct cancellation also covers failed deliveries returned to the shop.
        restore_order_stock(db, order)
        for package in order.packages:
            package.status = PackageStatus.CANCELLED

    # Auto-refund Escrow (Module 6)
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    refund_amount = 0.0
    refundable = (EscrowStatus.HELD, EscrowStatus.AWAITING_COD)
    if seller_rejection:
        refundable += (EscrowStatus.RELEASED, EscrowStatus.DISPUTED)
    if escrow and escrow.status in refundable:
        from app.modules.escrow.service import mark_refunded

        if escrow.status != EscrowStatus.AWAITING_COD:
            refund_amount = escrow.amount
        elif not unshipped:
            release_order_vouchers(db, order.id)
        mark_refunded(db, escrow, order.shop, reason)

    # Record status history
    history = OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.CANCELLED,
        changed_by_user_id=user.id,
        notes=f"Đơn hàng đã bị hủy. Lý do: {reason}. Tiền ký quỹ ({refund_amount:,.0f}đ) đã được tự động hoàn trả cho người mua."
    )
    db.add(history)

    # Audit log
    audit = AuditLog(
        event_type="ORDER_CANCELLED",
        order_id=order.id,
        user_id=user.id,
        details=json.dumps({
            "action": "Order cancelled before dispatch",
            "reason": reason,
            "refund_amount": refund_amount
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(order)

    return {
        "success": True,
        "message": f"Hủy đơn hàng thành công! Đã hoàn trả tiền ký quỹ {refund_amount:,.0f}đ cho người mua và hoàn tồn kho sản phẩm.",
        "order_id": order.id,
        "status": order.status,
        "refund_amount": refund_amount
    }
