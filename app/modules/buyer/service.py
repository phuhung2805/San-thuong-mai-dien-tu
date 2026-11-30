import datetime
import hmac
import json
import base64
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.config import settings
from app.models import (
    Package, Order, Shop, User, PackageStatus, OrderStatus, AuditLog,
    EscrowWallet, EscrowStatus, OrderStatusHistory, Product, PaymentMethod
)
from app.security import verify_package_token
from app.modules.escrow.service import complete_order_and_release


def _record_tamper(db: Session, order_id, user_id, details: str):
    db.add(AuditLog(event_type="TAMPER_DETECTED", order_id=order_id, user_id=user_id, details=details))
    db.commit()


def load_buyer_label(db: Session, buyer: User, qr_token: str):
    """
    Checks that a scanned label is genuine, unchanged, and the one issued for this buyer's order.
    Changes nothing except logging a tamper attempt. Returns (order, shop, package).
    """
    try:
        payload = json.loads(base64.urlsafe_b64decode(qr_token.encode("utf-8")).decode("utf-8"))
        order_id = payload.get("order_id")
        shop_id = payload.get("shop_id")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid QR Code payload format")

    # Read both statuses together so a concurrent scan cannot split the snapshot.
    label = (
        db.query(Order, Package)
        .outerjoin(Package, Package.order_id == Order.id)
        .filter(Order.id == order_id)
        .order_by(Package.id)
        .first()
    )
    if label is None:
        raise HTTPException(status_code=404, detail="Order not found")
    order, package = label

    # Anti-IDOR Guardrail: Ensure buyer is the actual purchaser
    if order.buyer_id != buyer.id:
        raise HTTPException(status_code=403, detail="Security Exception: You are not authorized to verify this order")

    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=404, detail="Origin shop not found")

    verification = verify_package_token(qr_token, shop.shop_secret)
    if not verification["valid"]:
        _record_tamper(db, order_id, buyer.id,
                       f"Buyer verification FAILED! Possible counterfeit/swapped parcel: {verification['error']}")
        raise HTTPException(
            status_code=400,
            detail=f"CẢNH BÁO AN TOÀN: Tem QR không hợp lệ hoặc đã bị làm giả/tráo đổi! ({verification['error']})"
        )

    if not package:
        raise HTTPException(status_code=404, detail="Package record missing")

    # A valid signature is not enough: it must be the label issued for this exact order.
    if order.shop_id != shop_id or not hmac.compare_digest(package.qr_code_data, qr_token):
        _record_tamper(db, order_id, buyer.id,
                       "Buyer verification FAILED! Token does not match the label issued for this order")
        raise HTTPException(status_code=400, detail="CẢNH BÁO AN TOÀN: Tem QR không phải tem đã cấp cho đơn hàng này!")

    return order, shop, package


def check_buyer_package(db: Session, buyer: User, qr_token: str):
    """Lets the buyer check a parcel before accepting it or paying COD. Moves no money and no status."""
    order, shop, package = load_buyer_label(db, buyer, qr_token)
    return {
        "genuine": True,
        "order_id": order.id,
        "shop_name": shop.shop_name,
        "order_status": order.status,
        "package_status": package.status,
        "payment_method": order.payment_method,
        "cod_amount": order.final_amount if order.payment_method == PaymentMethod.COD else 0,
        "items": [
            {"product_name": it.product.name if it.product else f"Sản phẩm #{it.product_id}", "quantity": it.quantity}
            for it in order.items
        ],
        "message": f"Tem hợp lệ: đây là kiện của đơn #{order.id} do {shop.shop_name} gửi. Việc kiểm tra chưa chuyển tiền cho ai."
    }


def process_buyer_verification(db: Session, buyer: User, qr_token: str, notes: str = None):
    """
    Handshake 2: the buyer accepts the parcel. The money stays held while the buyer inspects the goods;
    it is paid to the shop when the buyer confirms, or automatically when the inspection window ends.
    """
    order, shop, package = load_buyer_label(db, buyer, qr_token)

    if package.status == PackageStatus.DELIVERED and order.status in (OrderStatus.DELIVERED_VERIFIED, OrderStatus.COMPLETED):
        return {
            "success": True,
            "message": "Kiện hàng đã được xác nhận nhận trước đó.",
            "package_id": package.id,
            "order_id": order.id,
            "status": package.status,
            "order_status": order.status,
            "timestamp": package.verified_at.isoformat() if package.verified_at else None,
            "escrow_released": False,
            "release_at": None
        }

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

    now = datetime.datetime.utcnow()
    release_at = now + datetime.timedelta(days=settings.INSPECTION_DAYS)
    old_status = order.status
    # Conditional update: of several simultaneous scans, only one can take the package.
    claimed = db.query(Package).filter(
        Package.id == package.id, Package.status == PackageStatus.PICKED_UP
    ).update({Package.status: PackageStatus.DELIVERED, Package.verified_at: now}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Kiện hàng vừa được xác thực bởi một yêu cầu khác")
    order.status = OrderStatus.DELIVERED_VERIFIED

    for it in order.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if prod:
            prod.sold_count = (prod.sold_count or 0) + it.quantity

    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    if escrow:
        if escrow.status == EscrowStatus.AWAITING_COD:
            escrow.status = EscrowStatus.HELD  # The shipper collected the cash; the platform now holds it.
        escrow.release_at = release_at

    cod_note = " Tài xế đã thu tiền mặt COD, sàn tạm giữ khoản này." if order.payment_method == PaymentMethod.COD else ""
    db.add(OrderStatusHistory(
        order_id=order.id,
        old_status=old_status,
        new_status=OrderStatus.DELIVERED_VERIFIED,
        changed_by_user_id=buyer.id,
        notes=(f"Người mua đã quét tem nhận kiện.{cod_note} Sàn tiếp tục giữ tiền trong thời gian kiểm tra hàng "
               f"({settings.INSPECTION_DAYS} ngày), sau đó mới giải ngân cho Shop.")
    ))
    db.add(AuditLog(
        event_type="HANDSHAKE_DELIVERY",
        order_id=order.id,
        package_id=package.id,
        user_id=buyer.id,
        details=json.dumps({
            "action": "Buyer scanned physical QR parcel on arrival (Handshake 2)",
            "buyer_name": buyer.full_name,
            "shop_name": shop.shop_name,
            "anti_tamper_verified": True,
            "escrow_released": False,
            "release_at": release_at.isoformat()
        })
    ))
    db.commit()
    db.refresh(package)
    db.refresh(order)

    return {
        "success": True,
        "message": (f"Đã nhận kiện! Tem hợp lệ, đúng đơn và đúng Shop. Hãy mở hộp kiểm tra hàng. "
                    f"Sàn giữ tiền thêm {settings.INSPECTION_DAYS} ngày: nếu hàng có vấn đề, hãy gửi khiếu nại "
                    f"trong thời gian này; nếu hàng đúng, bấm 'Đã nhận đúng hàng' để trả tiền cho Shop."),
        "package_id": package.id,
        "order_id": order.id,
        "status": package.status,
        "order_status": order.status,
        "timestamp": now.isoformat(),
        "escrow_released": False,
        "release_at": release_at.isoformat()
    }


def confirm_receipt(db: Session, buyer: User, order_id: int):
    """The buyer is satisfied with the goods: end the inspection window early and pay the shop."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
    if order.buyer_id != buyer.id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xác nhận đơn hàng này")
    if order.status == OrderStatus.COMPLETED:
        return {"success": True, "order_id": order.id, "order_status": order.status,
                "escrow_released": False, "net_payout": 0, "message": "Đơn hàng đã hoàn thành trước đó."}
    if order.status != OrderStatus.DELIVERED_VERIFIED:
        raise HTTPException(status_code=400, detail=f"Chỉ xác nhận được đơn đã nhận kiện (Trạng thái hiện tại: {order.status})")

    released = complete_order_and_release(
        db, order, buyer.id,
        "Người mua xác nhận đã nhận đúng hàng, giải ngân cho Shop", "ESCROW_RELEASED"
    )
    db.commit()
    db.refresh(order)
    escrow = db.query(EscrowWallet).filter(EscrowWallet.order_id == order.id).first()
    return {
        "success": True,
        "order_id": order.id,
        "order_status": order.status,
        "escrow_released": released and escrow is not None and escrow.status == EscrowStatus.RELEASED,
        "net_payout": escrow.net_payout if escrow else 0,
        "message": "Cảm ơn bạn! Đơn hàng đã hoàn thành và tiền đã được chuyển cho Shop."
    }
