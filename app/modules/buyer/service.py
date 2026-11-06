import datetime
import hmac
import json
import base64
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import (
    Package, Order, Shop, User, PackageStatus, OrderStatus, AuditLog,
    EscrowWallet, EscrowStatus, OrderStatusHistory, Product
)
from app.security import verify_package_token
from app.modules.escrow.service import credit_shop_payout

def process_buyer_verification(db: Session, buyer: User, qr_token: str, notes: str = None):
    # 1. Parse token payload
    try:
        raw_json = base64.urlsafe_b64decode(qr_token.encode("utf-8")).decode("utf-8")
        payload = json.loads(raw_json)
        order_id = payload.get("order_id")
        shop_id = payload.get("shop_id")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid QR Code payload format")

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Anti-IDOR Guardrail: Ensure buyer is the actual purchaser
    if order.buyer_id != buyer.id and buyer.role != "Admin":
        raise HTTPException(status_code=403, detail="Security Exception: You are not authorized to verify this order")

    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=404, detail="Origin shop not found")

    # 2. Cryptographic Anti-Tamper Verification
    verification = verify_package_token(qr_token, shop.shop_secret)
    if not verification["valid"]:
        # Log tampering attempt
        audit = AuditLog(
            event_type="TAMPER_DETECTED",
            order_id=order_id,
            user_id=buyer.id,
            details=f"Buyer verification FAILED! Possible counterfeit/swapped parcel: {verification['error']}"
        )
        db.add(audit)
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"CẢNH BÁO AN TOÀN: Tem QR không hợp lệ hoặc đã bị làm giả/tráo đổi! ({verification['error']})"
        )

    # 3. Locate Package
    package = db.query(Package).filter(Package.order_id == order_id).first()
    if not package:
        raise HTTPException(status_code=404, detail="Package record missing")

    # A valid signature is not enough: it must be the label issued for this exact order.
    if order.shop_id != shop_id or not hmac.compare_digest(package.qr_code_data, qr_token):
        db.add(AuditLog(
            event_type="TAMPER_DETECTED",
            order_id=order_id,
            user_id=buyer.id,
            details="Buyer verification FAILED! Token does not match the label issued for this order"
        ))
        db.commit()
        raise HTTPException(status_code=400, detail="CẢNH BÁO AN TOÀN: Tem QR không phải tem đã cấp cho đơn hàng này!")

    if package.status == PackageStatus.DELIVERED and order.status == OrderStatus.DELIVERED_VERIFIED:
        return {
            "success": True,
            "message": "Package was already verified and delivered previously.",
            "package_id": package.id,
            "order_id": order.id,
            "status": package.status,
            "order_status": order.status,
            "timestamp": package.verified_at.isoformat() if package.verified_at else None
        }

    # Verify package was in transit
    if package.status != PackageStatus.PICKED_UP:
        raise HTTPException(
            status_code=400,
            detail=f"Kiện hàng chưa ở trạng thái đang giao (Trạng thái hiện tại: {package.status})"
        )

    # A disputed or cancelled order is frozen: scanning must not move it back to delivered.
    if order.status != OrderStatus.IN_TRANSIT:
        raise HTTPException(
            status_code=400,
            detail=f"Đơn hàng không ở trạng thái đang giao (Trạng thái hiện tại: {order.status})"
        )

    # 4. Handshake 2: Verify Delivery Authenticity
    now = datetime.datetime.utcnow()
    old_status = order.status
    # Conditional update: of several simultaneous scans, only one can take the package.
    claimed = db.query(Package).filter(
        Package.id == package.id, Package.status == PackageStatus.PICKED_UP
    ).update({Package.status: PackageStatus.DELIVERED, Package.verified_at: now}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Kiện hàng vừa được xác thực bởi một yêu cầu khác")
    order.status = OrderStatus.DELIVERED_VERIFIED

    # Update item sold counts
    for it in order.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if prod:
            prod.sold_count = (prod.sold_count or 0) + it.quantity

    # 5. Escrow Release Automation (Module 6 Trigger)
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    escrow_released = False
    payout_amount = 0.0

    if escrow and escrow.status == EscrowStatus.HELD:
        escrow_released = credit_shop_payout(
            db, escrow, shop,
            f"Giải ngân tiền hàng Đơn #{order.id} sau khi Khách quét QR xác thực thành công"
        )

    if escrow_released:
        payout_amount = escrow.net_payout
        commission_fee = escrow.commission_fee
        net_payout = escrow.net_payout

        # Log escrow release
        audit_escrow = AuditLog(
            event_type="ESCROW_RELEASED",
            order_id=order.id,
            package_id=package.id,
            user_id=buyer.id,
            details=json.dumps({
                "action": "Automated Escrow Fund Release on Verified Delivery",
                "gross_amount": escrow.amount,
                "platform_commission": commission_fee,
                "net_payout_to_seller": net_payout,
                "shop_id": shop.id,
                "shop_name": shop.shop_name
            })
        )
        db.add(audit_escrow)

    # 6. Record OrderStatusHistory
    history = OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.DELIVERED_VERIFIED,
        changed_by_user_id=buyer.id,
        notes="Người mua đã quét mã QR tem niêm phong vật lý. Xác thực nguồn gốc chính hãng thành công & tự động giải ngân ký quỹ."
    )
    db.add(history)

    # 7. Audit Handshake 2
    audit_delivery = AuditLog(
        event_type="HANDSHAKE_DELIVERY",
        order_id=order.id,
        package_id=package.id,
        user_id=buyer.id,
        details=json.dumps({
            "action": "Buyer scanned physical QR parcel on arrival (Handshake 2)",
            "buyer_name": buyer.full_name,
            "shop_name": shop.shop_name,
            "anti_tamper_verified": True,
            "escrow_released": escrow_released,
            "payout_amount": payout_amount
        })
    )
    db.add(audit_delivery)

    db.commit()
    db.refresh(package)
    db.refresh(order)

    return {
        "success": True,
        "message": "XÁC THỰC THÀNH CÔNG! Tem hợp lệ, đúng đơn hàng và đúng Shop đã gửi. Tiền đã được chuyển cho Shop. Nếu hàng bên trong có vấn đề, hãy gửi khiếu nại kèm video mở hộp.",
        "package_id": package.id,
        "order_id": order.id,
        "status": package.status,
        "order_status": order.status,
        "timestamp": now.isoformat(),
        "escrow_released": escrow_released,
        "net_payout": payout_amount
    }
