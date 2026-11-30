import datetime
import json
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import (
    Dispute, Order, Package, EscrowWallet, User, OrderStatus,
    EscrowStatus, DisputeStatus, AuditLog, OrderStatusHistory
)
from app.schemas import DisputeCreate, DisputeResolveRequest
from app.modules.escrow.service import credit_shop_payout, mark_refunded
from app.modules.order.service import restore_stock_if_unshipped

# A buyer can only dispute a parcel that has left the shop; before that, the order is simply cancelled.
DISPUTABLE_STATUSES = [OrderStatus.IN_TRANSIT, OrderStatus.DELIVERY_FAILED, OrderStatus.DELIVERED_VERIFIED]
DELIVERED_STATUSES = [OrderStatus.DELIVERED_VERIFIED, OrderStatus.COMPLETED]

# Each verdict: the dispute status it leads to, and whether the buyer gets the money back.
VERDICTS = {
    "REFUND_BUYER": (DisputeStatus.RESOLVED, True),
    "FLAG_FRAUD": (DisputeStatus.FRAUD_FLAGGED, True),
    "RELEASE_TO_SHOP": (DisputeStatus.RESOLVED, False),
    "REJECT_DISPUTE": (DisputeStatus.REJECTED, False),
}

FRAUD_FLAG_PENALTY = 40


def calculate_user_fraud_score(db: Session, user_id: int) -> int:
    """
    Module 8: Automated Fraud Score calculation formula:
    Score = (Upheld disputes * 15) + (Disputes ruled as fraud * 40) + (Tamper logs * 25) + (Failed deliveries * 10)
    A dispute the admin rejected does not count, so a buyer cannot damage a shop by filing baseless claims.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return 0

    score = 0
    disputes = None
    if user.role == "Shop" and user.shops:
        shop_ids = [s.id for s in user.shops]
        disputes = db.query(Dispute).join(Order, Dispute.order_id == Order.id).filter(Order.shop_id.in_(shop_ids))
    elif user.role == "Shipper":
        disputes = db.query(Dispute).join(Package, Dispute.package_id == Package.id).filter(Package.shipper_id == user.id)

    if disputes is not None:
        score += disputes.filter(Dispute.status != DisputeStatus.REJECTED).count() * 15
        if user.role == "Shop":
            score += disputes.filter(Dispute.status == DisputeStatus.FRAUD_FLAGGED).count() * FRAUD_FLAG_PENALTY

    tamper_logs = db.query(AuditLog).filter(AuditLog.user_id == user.id, AuditLog.event_type == "TAMPER_DETECTED").count()
    score += tamper_logs * 25

    if user.role == "Shipper":
        failed_pkgs = db.query(Package).filter(Package.shipper_id == user.id, Package.status == "DELIVERY_FAILED").count()
        score += failed_pkgs * 10

    user.fraud_score = min(100, score)
    db.commit()
    return user.fraud_score


def file_dispute(db: Session, reporter: User, req: DisputeCreate):
    order = db.query(Order).filter(Order.id == req.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Filing freezes escrow, so only the buyer of this order may do it.
    if order.buyer_id != reporter.id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền khiếu nại đơn hàng này")

    # One dispute per order: a verdict is final, so a rejected claim cannot be filed again.
    if db.query(Dispute).filter(Dispute.order_id == order.id).first():
        raise HTTPException(status_code=409, detail="Đơn hàng này đã có khiếu nại, mỗi đơn chỉ được khiếu nại một lần")

    if order.status not in DISPUTABLE_STATUSES:
        if order.status == OrderStatus.COMPLETED:
            detail = "Đơn hàng đã hoàn thành và tiền đã trả cho Shop, đã hết thời gian khiếu nại"
        elif order.status in (OrderStatus.PENDING, OrderStatus.PAID_ESCROW, OrderStatus.PACKED):
            detail = "Kiện hàng chưa rời Shop: hãy hủy đơn thay vì khiếu nại"
        else:
            detail = f"Không thể khiếu nại đơn hàng ở trạng thái {order.status}"
        raise HTTPException(status_code=400, detail=detail)

    package = db.query(Package).filter(Package.order_id == order.id).first()

    dispute = Dispute(
        order_id=order.id,
        package_id=package.id if package else None,
        reporter_id=reporter.id,
        reason=req.reason,
        notes=req.notes,
        proof_image=req.proof_image,
        status=DisputeStatus.OPEN
    )
    db.add(dispute)

    old_status = order.status
    order.status = OrderStatus.DISPUTED

    # Freeze the money the platform holds (a COD order in transit has none yet).
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    if escrow and escrow.status == EscrowStatus.HELD:
        escrow.status = EscrowStatus.DISPUTED

    db.add(OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.DISPUTED,
        changed_by_user_id=reporter.id,
        notes=f"Người mua gửi khiếu nại: '{req.reason}'. Tiền ký quỹ Escrow lập tức bị ĐÓNG BĂNG chờ Admin xử lý."
    ))

    if order.shop and order.shop.owner:
        calculate_user_fraud_score(db, order.shop.owner.id)
    if package and package.shipper:
        calculate_user_fraud_score(db, package.shipper.id)

    db.add(AuditLog(
        event_type="DISPUTE_FILED",
        order_id=order.id,
        package_id=package.id if package else None,
        user_id=reporter.id,
        details=json.dumps({
            "reason": req.reason,
            "escrow_frozen": True,
            "notes": req.notes,
            "proof_image": req.proof_image
        })
    ))
    db.commit()
    db.refresh(dispute)
    return dispute


def status_before_dispute(db: Session, order: Order) -> str:
    entry = db.query(OrderStatusHistory).filter(
        OrderStatusHistory.order_id == order.id,
        OrderStatusHistory.new_status == OrderStatus.DISPUTED
    ).order_by(OrderStatusHistory.id.desc()).first()
    return entry.old_status if entry else OrderStatus.IN_TRANSIT


def resolve_dispute(db: Session, dispute_id: int, admin_user: User, req: DisputeResolveRequest):
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(status_code=404, detail="Dispute not found")

    # A verdict moves money, so it can only be given once.
    if dispute.status not in [DisputeStatus.OPEN, DisputeStatus.INVESTIGATING]:
        raise HTTPException(status_code=409, detail="Khiếu nại này đã được phân xử")

    if req.action not in VERDICTS:
        raise HTTPException(status_code=400, detail=f"Hành động không hợp lệ: {req.action}")

    new_dispute_status, refund = VERDICTS[req.action]
    order = db.query(Order).filter(Order.id == dispute.order_id).first()
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first() if order else None
    shop = order.shop if order else None

    dispute.status = new_dispute_status
    dispute.resolved_at = datetime.datetime.utcnow()
    note = req.admin_notes

    if refund:
        if escrow:
            mark_refunded(db, escrow, shop,
                          f"Thu hồi tiền đã giải ngân Đơn #{dispute.order_id} theo phán quyết khiếu nại #{dispute.id}")
        if order:
            restore_stock_if_unshipped(db, order)
            new_status = OrderStatus.CANCELLED
            if req.action == "FLAG_FRAUD":
                history_note = "Trọng tài sàn xác định gian lận tráo hàng/tem giả: Hoàn tiền người mua và gắn cờ tài khoản lừa đảo."
            else:
                history_note = f"Trọng tài sàn chấp thuận khiếu nại: Hoàn 100% tiền ký quỹ cho người mua ({note or 'Bằng chứng hợp lệ'})"
    elif order:
        previous = status_before_dispute(db, order)
        if previous in DELIVERED_STATUSES:
            # The buyer has the goods and the claim failed: the shop is paid (never twice).
            if escrow and shop:
                credit_shop_payout(
                    db, escrow, shop,
                    f"Giải ngân ký quỹ Đơn #{order.id} sau khi Admin giải quyết khiếu nại ({note or 'Bác bỏ khiếu nại'})"
                )
            new_status = OrderStatus.COMPLETED
            history_note = f"Trọng tài sàn bác bỏ khiếu nại: Giải ngân tiền hàng cho Shop ({note or 'Tem và gói hàng hợp lệ'})"
        else:
            # Not delivered yet: nothing is owed to the shop. Unfreeze and let the delivery carry on.
            if escrow and escrow.status == EscrowStatus.DISPUTED:
                escrow.status = EscrowStatus.HELD
            new_status = previous
            history_note = (f"Trọng tài sàn bác bỏ khiếu nại. Kiện hàng chưa giao xong nên tiền tiếp tục được giữ, "
                            f"đơn trở lại trạng thái {previous} ({note or 'Không đủ căn cứ'})")

    if order:
        db.add(OrderStatusHistory(
            order_id=order.id,
            old_status=order.status,
            new_status=new_status,
            changed_by_user_id=admin_user.id,
            notes=history_note
        ))
        order.status = new_status

    db.add(AuditLog(
        event_type="DISPUTE_RESOLVED",
        order_id=dispute.order_id,
        user_id=admin_user.id,
        details=json.dumps({
            "action": req.action,
            "dispute_id": dispute.id,
            "admin_notes": note
        })
    ))
    db.flush()

    # Recompute from the record, so the fraud penalty survives any later recalculation.
    if shop and shop.owner:
        calculate_user_fraud_score(db, shop.owner.id)
    db.commit()
    db.refresh(dispute)
    return dispute
