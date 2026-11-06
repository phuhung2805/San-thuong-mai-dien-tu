from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import EscrowWallet, EscrowStatus, Order, Shop, AuditLog, OrderStatus, WalletTransaction, OrderStatusHistory
import json

def credit_shop_payout(db: Session, escrow: EscrowWallet, shop: Shop, description: str) -> bool:
    """
    Pays a shop out of escrow, at most once per order. Does not commit.
    Returns False if the payout had already happened.
    """
    if escrow.status == EscrowStatus.RELEASED:
        return False
    if escrow.status == EscrowStatus.REFUNDED:
        raise HTTPException(status_code=409, detail="Tiền ký quỹ đã hoàn cho người mua, không thể giải ngân cho Shop")

    commission = round(escrow.amount * (shop.commission_rate or 0.05), 2)
    payout = round(escrow.amount - commission, 2)

    escrow.commission_fee = commission
    escrow.net_payout = payout
    escrow.status = EscrowStatus.RELEASED
    shop.wallet_balance += payout

    db.add(WalletTransaction(
        shop_id=shop.id,
        order_id=escrow.order_id,
        amount=payout,
        transaction_type="PAYOUT_RELEASE",
        balance_after=shop.wallet_balance,
        description=description
    ))
    return True

def mark_refunded(db: Session, escrow: EscrowWallet, shop: Shop, description: str) -> None:
    """
    Marks escrow refunded, taking back the payout if the shop was already paid.
    The balance may go negative: the shop then owes the platform. Does not commit.
    """
    if escrow.status == EscrowStatus.REFUNDED:
        return

    if escrow.status == EscrowStatus.RELEASED and shop:
        clawback = escrow.net_payout or 0.0
        shop.wallet_balance -= clawback
        db.add(WalletTransaction(
            shop_id=shop.id,
            order_id=escrow.order_id,
            amount=-clawback,
            transaction_type="PAYOUT_CLAWBACK",
            balance_after=shop.wallet_balance,
            description=description
        ))

    escrow.status = EscrowStatus.REFUNDED

def release_escrow_funds(db: Session, order_id: int, admin_user_id: int = None):
    """
    Releases held escrow funds to the seller after deducting commission.
    """
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order_id).first()
    if not escrow:
        raise HTTPException(status_code=404, detail="Escrow record not found for this order")

    if escrow.status == EscrowStatus.RELEASED:
        return escrow

    shop = db.query(Shop).filter(Shop.id == escrow.shop_id).first()
    if not shop:
        raise HTTPException(status_code=404, detail="Shop not found")

    credit_shop_payout(db, escrow, shop, f"Giải ngân ký quỹ Đơn #{order_id} qua phán quyết Admin")

    audit = AuditLog(
        event_type="ESCROW_RELEASED",
        order_id=order_id,
        user_id=admin_user_id,
        details=json.dumps({
            "amount": escrow.amount,
            "commission": escrow.commission_fee,
            "net_payout": escrow.net_payout,
            "shop_name": shop.shop_name
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(escrow)
    return escrow

def refund_escrow_to_buyer(db: Session, order_id: int, admin_user_id: int = None, reason: str = ""):
    """
    Refunds held escrow funds back to the buyer (e.g. in dispute resolution).
    """
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order_id).first()
    if not escrow:
        raise HTTPException(status_code=404, detail="Escrow record not found")

    if escrow.status == EscrowStatus.REFUNDED:
        return escrow

    shop = db.query(Shop).filter(Shop.id == escrow.shop_id).first()
    mark_refunded(db, escrow, shop, f"Thu hồi tiền đã giải ngân Đơn #{order_id} do hoàn tiền cho người mua: {reason}")
    order = db.query(Order).filter(Order.id == order_id).first()
    if order:
        old_status = order.status
        order.status = OrderStatus.CANCELLED
        history = OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.CANCELLED,
            changed_by_user_id=admin_user_id,
            notes=f"Hoàn tiền ký quỹ về tài khoản người mua: {reason}"
        )
        db.add(history)

    audit = AuditLog(
        event_type="ESCROW_REFUNDED",
        order_id=order_id,
        user_id=admin_user_id,
        details=json.dumps({
            "action": "Escrow Refund to Buyer",
            "amount": escrow.amount,
            "reason": reason
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(escrow)
    return escrow
