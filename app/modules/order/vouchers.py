import datetime
from decimal import Decimal, ROUND_DOWN

from fastapi import HTTPException
from sqlalchemy import func, or_, select

from app.models import Voucher, VoucherUsage, VoucherUsageOrder


def merchandise_totals(groups):
    return {
        shop_id: sum(Decimal(str(row["unit_price"])) * row["quantity"] for row in rows)
        for shop_id, rows in groups.items()
    }


def user_usage_count(voucher_id, user_id):
    return select(func.count(VoucherUsage.id)).where(
        VoucherUsage.voucher_id == voucher_id, VoucherUsage.user_id == user_id
    ).scalar_subquery()


def discount_for(db, voucher, user_id, subtotal):
    now = datetime.datetime.utcnow()
    if not voucher.active:
        raise HTTPException(400, "Mã giảm giá đã ngừng áp dụng.")
    if now < voucher.starts_at:
        raise HTTPException(400, "Mã giảm giá chưa bắt đầu.")
    if now >= voucher.ends_at:
        raise HTTPException(400, "Mã giảm giá đã hết hạn.")
    if subtotal < voucher.min_order_value:
        raise HTTPException(400, f"Đơn hàng chưa đủ giá trị tối thiểu {voucher.min_order_value:,} ₫.")
    if voucher.usage_limit is not None and voucher.used_count >= voucher.usage_limit:
        raise HTTPException(400, "Mã giảm giá đã hết lượt sử dụng.")
    if db.scalar(select(user_usage_count(voucher.id, user_id))) >= voucher.per_user_limit:
        raise HTTPException(400, "Bạn đã hết lượt sử dụng mã này.")
    value = subtotal * voucher.value / 100 if voucher.type == "PERCENT" else Decimal(voucher.value)
    if voucher.max_discount is not None:
        value = min(value, Decimal(voucher.max_discount))
    value = min(subtotal, value).quantize(Decimal("1"), rounding=ROUND_DOWN)
    if value <= 0:
        raise HTTPException(400, "Đơn hàng không còn giá trị để áp dụng mã này.")
    return int(value)


def find_voucher(db, code, scope, shop_id=None):
    voucher = db.query(Voucher).filter(Voucher.code == code.strip().upper()).first()
    if voucher is None:
        raise HTTPException(400, "Không tìm thấy mã giảm giá.")
    if voucher.scope != scope or voucher.shop_id != shop_id:
        raise HTTPException(400, "Mã giảm giá không thuộc gian hàng hoặc phạm vi đã chọn.")
    return voucher


def split_discount(discount, totals):
    """Allocate whole đồng, with stable largest-remainder rounding."""
    if not discount:
        return {shop_id: 0 for shop_id in totals}
    total = sum(totals.values())
    shares = {shop_id: discount * subtotal / total for shop_id, subtotal in totals.items()}
    result = {shop_id: int(share) for shop_id, share in shares.items()}
    order = sorted(shares, key=lambda shop_id: (result[shop_id] - shares[shop_id], shop_id))
    for shop_id in order[:discount - sum(result.values())]:
        result[shop_id] += 1
    return result


def plan_discounts(db, user_id, selection, totals):
    shop_discounts = {}
    shop_vouchers = {}
    for shop_id, code in selection.shop_vouchers.items():
        if shop_id not in totals:
            raise HTTPException(400, "Mã giảm giá không thuộc gian hàng trong giỏ hàng.")
        voucher = find_voucher(db, code, "SHOP", shop_id)
        shop_discounts[shop_id] = discount_for(db, voucher, user_id, totals[shop_id])
        shop_vouchers[shop_id] = voucher
    platform = None
    discount = 0
    remaining = {shop_id: subtotal - shop_discounts.get(shop_id, 0) for shop_id, subtotal in totals.items()}
    if selection.platform_voucher:
        platform = find_voucher(db, selection.platform_voucher, "PLATFORM")
        discount = discount_for(db, platform, user_id, sum(remaining.values()))
    return shop_discounts, split_discount(discount, remaining), shop_vouchers, platform


def claim_voucher(db, voucher, user_id):
    now = datetime.datetime.utcnow()
    claimed = db.query(Voucher).filter(
        Voucher.id == voucher.id, Voucher.active.is_(True),
        Voucher.starts_at <= now, Voucher.ends_at > now,
        or_(Voucher.usage_limit.is_(None), Voucher.used_count < Voucher.usage_limit),
        user_usage_count(voucher.id, user_id) < Voucher.per_user_limit,
    ).update({Voucher.used_count: Voucher.used_count + 1}, synchronize_session=False)
    if not claimed:
        raise HTTPException(409, "Mã giảm giá đã hết lượt hoặc không còn hiệu lực.")
    usage = VoucherUsage(voucher_id=voucher.id, user_id=user_id)
    db.add(usage)
    db.flush()
    return usage


def release_order_vouchers(db, order_id):
    links = db.query(VoucherUsageOrder).filter_by(order_id=order_id).all()
    for link in links:
        db.delete(link)
        db.flush()
        if db.query(VoucherUsageOrder).filter_by(usage_id=link.usage_id).first():
            continue
        usage = db.get(VoucherUsage, link.usage_id)
        removed = db.query(VoucherUsage).filter_by(id=usage.id).delete(synchronize_session=False)
        if removed:
            db.query(Voucher).filter(Voucher.id == usage.voucher_id, Voucher.used_count > 0).update(
                {Voucher.used_count: Voucher.used_count - 1}, synchronize_session=False
            )
