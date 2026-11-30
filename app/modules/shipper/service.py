import datetime
import hmac
import json
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import Package, Order, Shop, User, PackageStatus, OrderStatus, AuditLog, OrderStatusHistory
from app.security import verify_package_token

def process_shipper_pickup(db: Session, shipper: User, qr_token: str, notes: str = None):
    # 1. Parse payload to find order_id and shop_id
    import base64
    try:
        raw_json = base64.urlsafe_b64decode(qr_token.encode("utf-8")).decode("utf-8")
        payload = json.loads(raw_json)
        order_id = payload.get("order_id")
        shop_id = payload.get("shop_id")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid QR Code payload format")

    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=404, detail="Shop registered on QR token not found")

    # 2. Cryptographic Anti-Tamper Verification
    verification = verify_package_token(qr_token, shop.shop_secret)
    if not verification["valid"]:
        # Log tampering attempt
        audit = AuditLog(
            event_type="TAMPER_DETECTED",
            order_id=order_id,
            user_id=shipper.id,
            details=f"Tampered QR token scanned during Shipper Pickup: {verification['error']}"
        )
        db.add(audit)
        db.commit()
        raise HTTPException(status_code=400, detail=f"Anti-Tamper Security Alert: {verification['error']}")

    # 3. Locate Package and Order
    package = db.query(Package).filter(Package.order_id == order_id).first()
    if not package:
        raise HTTPException(status_code=404, detail="Package record not found in system")

    if package.status != PackageStatus.CREATED:
        raise HTTPException(
            status_code=400,
            detail=f"Package is in status '{package.status}', cannot perform warehouse pickup"
        )

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Associated order not found")

    if order.shop_id != shop_id or not hmac.compare_digest(package.qr_code_data, qr_token):
        db.add(AuditLog(
            event_type="TAMPER_DETECTED",
            order_id=order_id,
            user_id=shipper.id,
            details="Shipper pickup FAILED! Token does not match the label issued for this order"
        ))
        db.commit()
        raise HTTPException(status_code=400, detail="Anti-Tamper Security Alert: QR token does not match this order")

    # 4. Perform Handshake 1: Transition states
    old_status = order.status
    package.shipper_id = shipper.id
    package.status = PackageStatus.PICKED_UP
    order.status = OrderStatus.IN_TRANSIT

    # Record OrderStatusHistory
    history = OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.IN_TRANSIT,
        changed_by_user_id=shipper.id,
        notes=f"Tài xế {shipper.full_name} ({shipper.phone}) đã quét mã nhận hàng tại kho {shop.shop_name}"
    )
    db.add(history)

    # 5. Audit Logging
    audit = AuditLog(
        event_type="HANDSHAKE_PICKUP",
        order_id=order.id,
        package_id=package.id,
        user_id=shipper.id,
        details=json.dumps({
            "action": "Shipper scanned package at Shop Warehouse (Handshake 1)",
            "shipper_name": shipper.full_name,
            "shipper_phone": shipper.phone,
            "shop_name": shop.shop_name,
            "timestamp": datetime.datetime.utcnow().isoformat()
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(package)
    db.refresh(order)

    return {
        "success": True,
        "message": f"Handshake 1 Verified! Package #{package.id} picked up from {shop.shop_name}. Order is now IN_TRANSIT.",
        "package_id": package.id,
        "order_id": order.id,
        "status": package.status,
        "order_status": order.status,
        "delivery_address": order.shipping_address,
        "masked_phone": order.masked_phone
    }

def report_delivery_failed(db: Session, shipper: User, package_id: int, reason: str, notes: str = None):
    package = db.query(Package).filter(Package.id == package_id).first()
    if not package:
        raise HTTPException(status_code=404, detail="Không tìm thấy kiện hàng")

    if package.shipper_id != shipper.id and shipper.role != "Admin":
        raise HTTPException(status_code=403, detail="Bạn không có quyền báo giao thất bại cho đơn hàng này")

    order = db.query(Order).filter(Order.id == package.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng liên kết")

    # A delivered, disputed or cancelled order must not be rewritten as a failed delivery.
    if package.status != PackageStatus.PICKED_UP or order.status != OrderStatus.IN_TRANSIT:
        raise HTTPException(status_code=400, detail="Chỉ báo giao thất bại cho kiện hàng đang giao")

    old_status = order.status
    package.status = PackageStatus.DELIVERY_FAILED
    package.failed_reason = reason
    order.status = OrderStatus.DELIVERY_FAILED

    history = OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.DELIVERY_FAILED,
        changed_by_user_id=shipper.id,
        notes=f"Giao hàng thất bại: {reason}. Ghi chú: {notes or 'Không có'}"
    )
    db.add(history)

    audit = AuditLog(
        event_type="DELIVERY_FAILED",
        order_id=order.id,
        package_id=package.id,
        user_id=shipper.id,
        details=json.dumps({
            "action": "Shipper reported delivery failure",
            "reason": reason,
            "notes": notes,
            "shipper_name": shipper.full_name
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(package)
    db.refresh(order)

    return {
        "success": True,
        "message": f"Đã ghi nhận giao hàng thất bại với lý do: {reason}",
        "package_id": package.id,
        "order_id": order.id,
        "status": package.status,
        "order_status": order.status,
        "failed_reason": reason
    }


def reattempt_delivery(db: Session, shipper: User, package_id: int):
    """DELIVERY_FAILED -> back in transit with the same shipper, so the buyer can still receive and scan it."""
    package = db.query(Package).filter(Package.id == package_id).first()
    if not package:
        raise HTTPException(status_code=404, detail="Không tìm thấy kiện hàng")
    if package.shipper_id != shipper.id:
        raise HTTPException(status_code=403, detail="Bạn không phụ trách kiện hàng này")

    order = db.query(Order).filter(Order.id == package.order_id).first()
    if package.status != PackageStatus.DELIVERY_FAILED or not order or order.status != OrderStatus.DELIVERY_FAILED:
        raise HTTPException(status_code=400, detail="Chỉ giao lại được kiện hàng đã báo giao thất bại")

    package.status = PackageStatus.PICKED_UP
    order.status = OrderStatus.IN_TRANSIT
    db.add(OrderStatusHistory(
        order_id=order.id,
        old_status=OrderStatus.DELIVERY_FAILED,
        new_status=OrderStatus.IN_TRANSIT,
        changed_by_user_id=shipper.id,
        notes=f"Tài xế {shipper.full_name} giao lại kiện hàng (lần trước: {package.failed_reason or 'không rõ lý do'})"
    ))
    db.add(AuditLog(
        event_type="DELIVERY_REATTEMPT",
        order_id=order.id,
        package_id=package.id,
        user_id=shipper.id,
        details=json.dumps({"action": "Shipper reattempts delivery", "previous_failure": package.failed_reason})
    ))
    db.commit()
    return {
        "success": True,
        "message": f"Kiện hàng #{package.id} đã chuyển lại sang trạng thái đang giao",
        "package_id": package.id,
        "order_id": order.id,
        "status": package.status,
        "order_status": order.status
    }
