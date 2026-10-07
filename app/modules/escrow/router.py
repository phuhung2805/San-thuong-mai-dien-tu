import io
import base64
import qrcode
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, EscrowWallet, UserRole, WalletTransaction, Shop
from app.schemas import EscrowResponse, WalletTransactionResponse
from app.modules.auth.dependencies import require_role
from app.modules.escrow.service import release_escrow_funds, refund_escrow_to_buyer

router = APIRouter(prefix="/api/escrow", tags=["Module 6: Payment & Escrow Lock"])

@router.get("/order/{order_id}", response_model=EscrowResponse)
def get_order_escrow_status(
    order_id: int,
    current_user: User = Depends(require_role([UserRole.BUYER, UserRole.SHOP, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order_id).first()
    if not escrow:
        raise HTTPException(status_code=404, detail="No escrow record found for this order")
    
    # IDOR check: only buyer, shop owner, or admin can inspect escrow details
    if current_user.role == UserRole.BUYER and escrow.buyer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    if current_user.role == UserRole.SHOP:
        shop = current_user.shops[0] if current_user.shops else None
        if not shop or shop.id != escrow.shop_id:
            raise HTTPException(status_code=403, detail="Forbidden")

    return escrow

@router.get("/shop-transactions", response_model=List[WalletTransactionResponse])
def get_shop_wallet_transactions(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_role([UserRole.SHOP, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Module 6: View transaction history and balance fluctuations for shop wallet.
    """
    if current_user.role == UserRole.SHOP:
        shop = db.query(Shop).filter(Shop.owner_id == current_user.id).first()
        if not shop:
            return []
        shop_id = shop.id
    else:
        shop_id = None

    query = db.query(WalletTransaction)
    if shop_id:
        query = query.filter(WalletTransaction.shop_id == shop_id)
    
    txs = query.order_by(WalletTransaction.created_at.desc()).limit(limit).all()
    return txs

@router.get("/mock-qr-payment")
def generate_mock_payment_qr(
    amount: float = Query(..., gt=0),
    payment_method: str = Query("VNPAY_ESCROW"),
    order_ref: str = Query("ORD-SAMPLE")
):
    """
    Module 6: Generates a realistic dynamic QR payment code for simulated Momo/VNPAY/VietQR.
    """
    payload = f"00020101021238540010A0000007270124{payment_method}5303704540{int(amount)}5802VN62180814{order_ref}6304"
    
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1e1b4b" if "VNPAY" in payment_method else "#a21caf", back_color="#ffffff")
    
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    qr_b64 = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("utf-8")

    return {
        "payment_method": payment_method,
        "amount": amount,
        "order_ref": order_ref,
        "qr_payload": payload,
        "qr_image_base64": qr_b64,
        "expires_in_seconds": 300
    }

@router.post("/order/{order_id}/release", response_model=EscrowResponse)
def manual_escrow_release(
    order_id: int,
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Admin manual release of escrow funds in case of dispute resolution.
    """
    return release_escrow_funds(db, order_id, admin_user_id=current_user.id)

@router.post("/order/{order_id}/refund", response_model=EscrowResponse)
def manual_escrow_refund(
    order_id: int,
    reason: str = "Admin approved refund",
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Admin manual refund of escrow funds back to buyer.
    """
    return refund_escrow_to_buyer(db, order_id, admin_user_id=current_user.id, reason=reason)
