from typing import List
from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Order, Package, Product, UserRole, OrderStatusHistory
from app.modules.discovery.availability import public_products
from app.schemas import CheckoutRequest, CancelOrderRequest, OrderStatusHistoryResponse, ShippingQuoteRequest
from app.modules.auth.dependencies import require_role, get_current_user
from app.modules.order.service import process_checkout, cancel_order_and_refund, quote_shipping

router = APIRouter(prefix="/api/orders", tags=["Module 5: Cart & Multi-Vendor Split"])

def get_order_for_user(db: Session, order_id: int, user: User) -> Order:
    """The order, if this user is its buyer, its shop, its assigned shipper or an Admin."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    allowed = user.role == UserRole.ADMIN or order.buyer_id == user.id
    if user.role == UserRole.SHOP:
        allowed = any(shop.id == order.shop_id for shop in user.shops)
    elif user.role == UserRole.SHIPPER:
        allowed = db.query(Package).filter(
            Package.order_id == order.id, Package.shipper_id == user.id
        ).first() is not None
    if not allowed:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem đơn hàng này")
    return order

@router.post("/shipping-quote")
def get_shipping_quote(req: ShippingQuoteRequest, db: Session = Depends(get_db)):
    """Shipping fee per shop, so the cart shows the same amount checkout charges."""
    return quote_shipping(db, req)

@router.post("/cart-availability")
def cart_availability(product_ids: List[int] = Body(embed=True), db: Session = Depends(get_db)):
    return [row.id for row in public_products(db).filter(Product.id.in_(product_ids)).with_entities(Product.id)]

@router.post("/checkout")
def checkout_cart(
    req: CheckoutRequest,
    current_user: User = Depends(require_role([UserRole.BUYER])),
    db: Session = Depends(get_db)
):
    """
    Submits unified cart, automatically splits into sub-orders grouped by shop_id,
    locks payment in escrow, and prepares packaging requests.
    """
    sub_orders = process_checkout(db, current_user, req)
    return {
        "message": f"Đặt hàng thành công! Đã tách thành {len(sub_orders)} kiện hàng tương ứng từng Shop.",
        "orders": sub_orders
    }

@router.get("/{order_id}")
def get_order_details(
    order_id: int,
    current_user: User = Depends(require_role([UserRole.BUYER, UserRole.SHOP, UserRole.SHIPPER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    order = get_order_for_user(db, order_id, current_user)

    history = db.query(OrderStatusHistory).filter(OrderStatusHistory.order_id == order.id).order_by(OrderStatusHistory.created_at.asc()).all()

    return {
        "id": order.id,
        "buyer_id": order.buyer_id,
        "shop_id": order.shop_id,
        "total_amount": order.total_amount,
        "shipping_fee": order.shipping_fee,
        "shop_discount": order.shop_discount,
        "platform_discount": order.platform_discount,
        "final_amount": order.final_amount,
        "status": order.status,
        "shipping_address": order.shipping_address,
        "masked_phone": order.masked_phone,
        "payment_method": order.payment_method,
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product.name if it.product else "",
                "variant_id": it.variant_id,
                "variant_name": it.variant_name,
                "quantity": it.quantity,
                "unit_price": it.unit_price
            } for it in order.items
        ],
        "status_history": [
            {
                "id": h.id,
                "order_id": h.order_id,
                "old_status": h.old_status,
                "new_status": h.new_status,
                "notes": h.notes,
                "created_at": h.created_at.isoformat()
            } for h in history
        ]
    }

@router.post("/{order_id}/cancel")
def cancel_order(
    order_id: int,
    req: CancelOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Module 5 & 6: Cancel order before shipper pickup and automatically trigger escrow refund.
    """
    return cancel_order_and_refund(db, order_id, current_user, req.reason)

@router.get("/{order_id}/history", response_model=List[OrderStatusHistoryResponse])
def get_order_history(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Module 5: Returns the complete state machine lifecycle audit trail for an order.
    """
    get_order_for_user(db, order_id, current_user)
    history = db.query(OrderStatusHistory).filter(OrderStatusHistory.order_id == order_id).order_by(OrderStatusHistory.created_at.asc()).all()
    return history
