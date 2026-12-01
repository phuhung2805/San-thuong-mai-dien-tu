from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Order, Package, Shop, UserRole, OrderStatusHistory, EscrowWallet
from app.schemas import QRVerificationRequest, OrderResponse
from app.modules.auth.dependencies import require_role
from app.modules.buyer.service import process_buyer_verification, check_buyer_package, confirm_receipt
from app.modules.escrow.service import release_due_escrows
from app.modules.discovery.router import parse_images_list

router = APIRouter(prefix="/api/buyer", tags=["Module 4: Buyer Safe Verification"])

@router.get("/orders")
def get_buyer_orders(
    current_user: User = Depends(require_role([UserRole.BUYER, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Returns list of orders placed by the current buyer with live tracking details and status history timeline.
    """
    release_due_escrows(db)
    orders = db.query(Order).filter(Order.buyer_id == current_user.id).order_by(Order.created_at.desc()).all()
    results = []
    for ord in orders:
        shop = db.query(Shop).filter(Shop.id == ord.shop_id).first()
        pkg = db.query(Package).filter(Package.order_id == ord.id).first()
        escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == ord.id).first()
        history_list = db.query(OrderStatusHistory).filter(OrderStatusHistory.order_id == ord.id).order_by(OrderStatusHistory.created_at.asc()).all()

        results.append({
            "id": ord.id,
            "shop_id": ord.shop_id,
            "shop_name": shop.shop_name if shop else "Đa gian hàng",
            "total_amount": ord.total_amount,
            "shipping_fee": ord.shipping_fee,
            "shop_discount": ord.shop_discount,
            "platform_discount": ord.platform_discount,
            "final_amount": ord.final_amount,
            "status": ord.status,
            "shipping_address": ord.shipping_address,
            "masked_phone": ord.masked_phone,
            "payment_method": ord.payment_method,
            "created_at": ord.created_at.isoformat(),
            "escrow_status": escrow.status if escrow else None,
            "release_at": escrow.release_at.isoformat() if escrow and escrow.release_at else None,
            "items": [
                {
                    "id": it.id,
                    "product_id": it.product_id,
                    "product_name": it.product.name if it.product else f"Sản phẩm #{it.product_id}",
                    "variant_id": it.variant_id,
                    "variant_name": it.variant_name,
                    "image": next(iter(parse_images_list(it.product.images)), None) if it.product else None,
                    "quantity": it.quantity,
                    "unit_price": it.unit_price
                } for it in ord.items
            ],
            "package": {
                "id": pkg.id,
                "status": pkg.status,
                "failed_reason": pkg.failed_reason,
                "created_at": pkg.created_at.isoformat(),
                "verified_at": pkg.verified_at.isoformat() if pkg.verified_at else None
            } if pkg else None,
            "status_history": [
                {
                    "id": h.id,
                    "old_status": h.old_status,
                    "new_status": h.new_status,
                    "notes": h.notes,
                    "created_at": h.created_at.isoformat()
                } for h in history_list
            ]
        })
    return results

@router.post("/verify-package")
def buyer_verify_package(
    req: QRVerificationRequest,
    current_user: User = Depends(require_role([UserRole.BUYER])),
    db: Session = Depends(get_db)
):
    """
    Handshake 2: the buyer accepts the parcel. Funds stay held during the inspection window.
    """
    return process_buyer_verification(db, current_user, req.qr_token, req.notes)

@router.post("/check-package")
def buyer_check_package(
    req: QRVerificationRequest,
    current_user: User = Depends(require_role([UserRole.BUYER])),
    db: Session = Depends(get_db)
):
    """
    Checks a parcel's label before accepting it or paying COD. Changes no status and moves no money.
    """
    return check_buyer_package(db, current_user, req.qr_token)

@router.post("/orders/{order_id}/confirm-receipt")
def buyer_confirm_receipt(
    order_id: int,
    current_user: User = Depends(require_role([UserRole.BUYER])),
    db: Session = Depends(get_db)
):
    """
    The buyer has inspected the goods and is satisfied: the shop is paid now, not at the end of the window.
    """
    return confirm_receipt(db, current_user, order_id)
