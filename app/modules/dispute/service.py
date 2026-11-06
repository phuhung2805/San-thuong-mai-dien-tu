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

def calculate_user_fraud_score(db: Session, user_id: int) -> int:
    """
    Module 8: Automated Fraud Score calculation formula:
    Score = (Disputes * 15) + (Tamper logs * 25) + (Failed deliveries * 10)
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return 0

    score = 0
    # 1. Check disputes involving this user's shops or deliveries
    if user.role == "Shop" and user.shops:
        shop_ids = [s.id for s in user.shops]
        shop_disputes = db.query(Dispute).join(Order, Dispute.order_id == Order.id).filter(Order.shop_id.in_(shop_ids)).count()
        score += shop_disputes * 15

    elif user.role == "Shipper":
        shipper_disputes = db.query(Dispute).join(Package, Dispute.package_id == Package.id).filter(Package.shipper_id == user.id).count()
        score += shipper_disputes * 15

    # 2. Check tamper audit logs
    tamper_logs = db.query(AuditLog).filter(AuditLog.user_id == user.id, AuditLog.event_type == "TAMPER_DETECTED").count()
    score += tamper_logs * 25

    # 3. Check delivery failure count for shipper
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

    if order.status == OrderStatus.CANCELLED:
        raise HTTPException(status_code=400, detail="Đơn hàng đã hủy, không thể khiếu nại")

    open_dispute = db.query(Dispute).filter(
        Dispute.order_id == order.id,
        Dispute.status.in_([DisputeStatus.OPEN, DisputeStatus.INVESTIGATING])
    ).first()
    if open_dispute:
        raise HTTPException(status_code=409, detail="Đơn hàng này đã có khiếu nại đang được xử lý")

    package = db.query(Package).filter(Package.order_id == order.id).first()

    # Create dispute record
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

    # 1. Update Order status to DISPUTED
    old_status = order.status
    order.status = OrderStatus.DISPUTED

    # 2. Freeze Escrow Immediately (Lock Escrow)
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    if escrow and escrow.status == EscrowStatus.HELD:
        escrow.status = EscrowStatus.DISPUTED

    # 3. Update OrderStatusHistory
    history = OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.DISPUTED,
        changed_by_user_id=reporter.id,
        notes=f"Người mua gửi khiếu nại: '{req.reason}'. Tiền ký quỹ Escrow lập tức bị ĐÓNG BĂNG chờ Admin xử lý."
    )
    db.add(history)

    # 4. Flag suspect shop and shipper with fraud warning score
    if order.shop and order.shop.owner:
        calculate_user_fraud_score(db, order.shop.owner.id)
    if package and package.shipper:
        calculate_user_fraud_score(db, package.shipper.id)

    # 5. Audit Log
    audit = AuditLog(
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
    )
    db.add(audit)
    db.commit()
    db.refresh(dispute)
    return dispute

def resolve_dispute(db: Session, dispute_id: int, admin_user: User, req: DisputeResolveRequest):
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(status_code=404, detail="Dispute not found")

    # A verdict moves money, so it can only be given once.
    if dispute.status not in [DisputeStatus.OPEN, DisputeStatus.INVESTIGATING]:
        raise HTTPException(status_code=409, detail="Khiếu nại này đã được phân xử")

    if req.action not in ["REFUND_BUYER", "RELEASE_TO_SHOP", "REJECT_DISPUTE", "FLAG_FRAUD"]:
        raise HTTPException(status_code=400, detail=f"Hành động không hợp lệ: {req.action}")

    order = db.query(Order).filter(Order.id == dispute.order_id).first()
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first() if order else None
    shop = order.shop if order else None
    clawback_note = f"Thu hồi tiền đã giải ngân Đơn #{dispute.order_id} theo phán quyết khiếu nại #{dispute.id}"

    dispute.status = req.status
    dispute.resolved_at = datetime.datetime.utcnow()

    if req.action == "REFUND_BUYER":
        if escrow:
            mark_refunded(db, escrow, shop, clawback_note)
        if order:
            old_status = order.status
            order.status = OrderStatus.CANCELLED
            history = OrderStatusHistory(
                order_id=order.id,
                old_status=old_status,
                new_status=OrderStatus.CANCELLED,
                changed_by_user_id=admin_user.id,
                notes=f"Trọng tài sàn chấp thuận khiếu nại: Hoàn 100% tiền ký quỹ cho người mua ({req.admin_notes or 'Bằng chứng hợp lệ'})"
            )
            db.add(history)

    elif req.action in ["RELEASE_TO_SHOP", "REJECT_DISPUTE"]:
        dispute.status = DisputeStatus.RESOLVED if req.action == "RELEASE_TO_SHOP" else DisputeStatus.REJECTED
        if escrow and order and order.shop:
            # No second payout if the buyer's scan had already released the funds.
            credit_shop_payout(
                db, escrow, order.shop,
                f"Giải ngân ký quỹ Đơn #{order.id} sau khi Admin giải quyết khiếu nại ({req.admin_notes or 'Bác bỏ khiếu nại'})"
            )

            old_status = order.status
            order.status = OrderStatus.COMPLETED
            history = OrderStatusHistory(
                order_id=order.id,
                old_status=old_status,
                new_status=OrderStatus.COMPLETED,
                changed_by_user_id=admin_user.id,
                notes=f"Trọng tài sàn bác bỏ khiếu nại: Giải ngân tiền hàng cho Shop ({req.admin_notes or 'Tem và gói hàng hợp lệ'})"
            )
            db.add(history)

    elif req.action == "FLAG_FRAUD":
        dispute.status = DisputeStatus.FRAUD_FLAGGED
        if order and order.shop and order.shop.owner:
            order.shop.owner.fraud_score = min(100, order.shop.owner.fraud_score + 40)
        if escrow:
            mark_refunded(db, escrow, shop, clawback_note)
        if order:
            old_status = order.status
            order.status = OrderStatus.CANCELLED
            history = OrderStatusHistory(
                order_id=order.id,
                old_status=old_status,
                new_status=OrderStatus.CANCELLED,
                changed_by_user_id=admin_user.id,
                notes=f"Trọng tài sàn xác định gian lận tráo hàng/tem giả: Hoàn tiền người mua và gắn cờ tài khoản lừa đảo."
            )
            db.add(history)

    audit = AuditLog(
        event_type="DISPUTE_RESOLVED",
        order_id=dispute.order_id,
        user_id=admin_user.id,
        details=json.dumps({
            "action": req.action,
            "dispute_id": dispute.id,
            "admin_notes": req.admin_notes
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(dispute)
    return dispute
