import datetime
import json
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import EscrowWallet, EscrowStatus, Order, Shop, AuditLog, OrderStatus, WalletTransaction, OrderStatusHistory

def credit_shop_payout(db: Session, escrow: EscrowWallet, shop: Shop, description: str) -> bool:
    """
    Pays a shop out of escrow, at most once per order, even under concurrent requests.
    Does not commit. Returns False if the payout had already happened.
    """
    if escrow.status == EscrowStatus.AWAITING_COD:
        raise HTTPException(status_code=409, detail="Đơn COD chưa thu được tiền mặt, chưa thể giải ngân cho Shop")

    payout_base = escrow.amount + (escrow.order.platform_discount or 0)
    commission_rate = shop.commission_rate if shop.commission_rate is not None else 0.05
    commission = round(payout_base * commission_rate, 2)
    payout = round(payout_base - commission, 2)

    claimed = db.query(EscrowWallet).filter(
        EscrowWallet.id == escrow.id,
        EscrowWallet.status.notin_([EscrowStatus.RELEASED, EscrowStatus.REFUNDED])
    ).update({
        EscrowWallet.status: EscrowStatus.RELEASED,
        EscrowWallet.commission_fee: commission,
        EscrowWallet.net_payout: payout
    }, synchronize_session=False)
    db.refresh(escrow)

    if not claimed:
        if escrow.status == EscrowStatus.REFUNDED:
            raise HTTPException(status_code=409, detail="Tiền ký quỹ đã hoàn cho người mua, không thể giải ngân cho Shop")
        return False

    db.query(Shop).filter(Shop.id == shop.id).update(
        {Shop.wallet_balance: Shop.wallet_balance + payout}, synchronize_session=False
    )
    db.refresh(shop)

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
    was_released = db.query(EscrowWallet).filter(
        EscrowWallet.id == escrow.id, EscrowWallet.status == EscrowStatus.RELEASED
    ).update({EscrowWallet.status: EscrowStatus.REFUNDED}, synchronize_session=False)

    db.query(EscrowWallet).filter(
        EscrowWallet.id == escrow.id, EscrowWallet.status != EscrowStatus.REFUNDED
    ).update({EscrowWallet.status: EscrowStatus.REFUNDED}, synchronize_session=False)
    db.refresh(escrow)

    if was_released and shop:
        clawback = escrow.net_payout or 0.0
        db.query(Shop).filter(Shop.id == shop.id).update(
            {Shop.wallet_balance: Shop.wallet_balance - clawback}, synchronize_session=False
        )
        db.refresh(shop)
        db.add(WalletTransaction(
            shop_id=shop.id,
            order_id=escrow.order_id,
            amount=-clawback,
            transaction_type="PAYOUT_CLAWBACK",
            balance_after=shop.wallet_balance,
            description=description
        ))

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

    order = db.query(Order).filter(Order.id == order_id).first()
    if order and order.status == OrderStatus.DELIVERED_VERIFIED:
        order.status = OrderStatus.COMPLETED
        db.add(OrderStatusHistory(
            order_id=order.id,
            old_status=OrderStatus.DELIVERED_VERIFIED,
            new_status=OrderStatus.COMPLETED,
            changed_by_user_id=admin_user_id,
            notes="Quản trị viên giải ngân trước khi hết thời gian kiểm tra hàng"
        ))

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

    from app.modules.order.service import restore_stock_if_unshipped

    shop = db.query(Shop).filter(Shop.id == escrow.shop_id).first()
    mark_refunded(db, escrow, shop, f"Thu hồi tiền đã giải ngân Đơn #{order_id} do hoàn tiền cho người mua: {reason}")
    order = db.query(Order).filter(Order.id == order_id).first()
    if order:
        restore_stock_if_unshipped(db, order)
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


def complete_order_and_release(db: Session, order: Order, actor_id, note: str, event: str) -> bool:
    """
    Ends the buyer's inspection window: pays the shop and marks the order COMPLETED.
    Does not commit. Returns False if another request completed the order first.
    """
    claimed = db.query(Order).filter(
        Order.id == order.id, Order.status == OrderStatus.DELIVERED_VERIFIED
    ).update({Order.status: OrderStatus.COMPLETED}, synchronize_session=False)
    if not claimed:
        return False
    db.refresh(order)

    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    shop = db.query(Shop).filter(Shop.id == order.shop_id).first()
    released = bool(escrow and shop) and credit_shop_payout(db, escrow, shop, f"Giải ngân Đơn #{order.id}: {note}")

    db.add(OrderStatusHistory(
        order_id=order.id,
        old_status=OrderStatus.DELIVERED_VERIFIED,
        new_status=OrderStatus.COMPLETED,
        changed_by_user_id=actor_id,
        notes=note
    ))
    db.add(AuditLog(
        event_type=event,
        order_id=order.id,
        user_id=actor_id,
        details=json.dumps({
            "action": note,
            "escrow_released": released,
            "gross_amount": escrow.amount if escrow else 0,
            "platform_commission": escrow.commission_fee if released else 0,
            "net_payout_to_seller": escrow.net_payout if released else 0
        })
    ))
    return True


def release_due_escrows(db: Session, now: datetime.datetime = None) -> int:
    """Pays out every order whose inspection window has ended without a dispute. Returns how many."""
    now = now or datetime.datetime.utcnow()
    due = db.query(Order).join(EscrowWallet, EscrowWallet.order_id == Order.id).filter(
        Order.status == OrderStatus.DELIVERED_VERIFIED,
        EscrowWallet.status == EscrowStatus.HELD,
        EscrowWallet.release_at != None,
        EscrowWallet.release_at <= now
    ).all()
    count = 0
    for order in due:
        if complete_order_and_release(
            db, order, None,
            "Hết thời gian kiểm tra hàng mà người mua không khiếu nại, hệ thống tự động giải ngân",
            "ESCROW_AUTO_RELEASED"
        ):
            count += 1
    db.commit()
    return count
