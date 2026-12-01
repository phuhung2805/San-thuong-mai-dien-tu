import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Shop, User, UserRole, Voucher
from app.modules.auth.dependencies import require_role
from app.modules.order.service import group_cart_items
from app.modules.order.vouchers import discount_for, merchandise_totals, plan_discounts
from app.schemas import CartItemInput, VoucherSelection

router = APIRouter(prefix="/api", tags=["Module 4: Vouchers"])
buyer_only = require_role([UserRole.BUYER])
voucher_manager = require_role([UserRole.SHOP, UserRole.ADMIN])


class VoucherInput(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_-]{2,40}$")
    type: Literal["PERCENT", "FIXED"]
    value: int = Field(gt=0)
    max_discount: int | None = Field(default=None, gt=0)
    min_order_value: int = Field(default=0, ge=0)
    starts_at: datetime.datetime
    ends_at: datetime.datetime
    usage_limit: int | None = Field(default=None, gt=0)
    per_user_limit: int = Field(default=1, gt=0)
    active: bool = True

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, code):
        return code.strip().upper() if isinstance(code, str) else code

    @field_validator("starts_at", "ends_at")
    @classmethod
    def utc_date(cls, value):
        if value.tzinfo:
            return value.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return value

    @model_validator(mode="after")
    def validate_terms(self):
        if self.starts_at >= self.ends_at:
            raise ValueError("Thời điểm kết thúc phải sau thời điểm bắt đầu.")
        if self.type == "PERCENT" and self.value > 100:
            raise ValueError("Phần trăm giảm không được vượt quá 100.")
        return self


class VoucherInfo(VoucherInput):
    id: int
    shop_id: int | None
    scope: str
    used_count: int

    model_config = {"from_attributes": True}


def owned_vouchers(db, user):
    query = db.query(Voucher)
    if user.role == UserRole.ADMIN:
        return query.filter(Voucher.scope == "PLATFORM")
    return query.filter(Voucher.scope == "SHOP", Voucher.shop_id.in_(
        db.query(Shop.id).filter_by(owner_id=user.id)
    ))


@router.get("/vouchers/manage", response_model=list[VoucherInfo])
def manage_vouchers(db: Session = Depends(get_db), user: User = Depends(voucher_manager)):
    return owned_vouchers(db, user).order_by(Voucher.id.desc()).all()


def save_voucher(db, voucher, req):
    for key, value in req.model_dump().items():
        setattr(voucher, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Mã giảm giá đã tồn tại.")
    return voucher


@router.post("/vouchers/manage", response_model=VoucherInfo)
def create_voucher(req: VoucherInput, db: Session = Depends(get_db), user: User = Depends(voucher_manager)):
    voucher = Voucher(scope="PLATFORM")
    if user.role == UserRole.SHOP:
        shop = db.query(Shop).filter_by(owner_id=user.id).order_by(Shop.id).first()
        if not shop:
            raise HTTPException(404, "Không tìm thấy gian hàng.")
        voucher.scope = "SHOP"
        voucher.shop_id = shop.id
    db.add(voucher)
    return save_voucher(db, voucher, req)


@router.put("/vouchers/manage/{voucher_id}", response_model=VoucherInfo)
def edit_voucher(voucher_id: int, req: VoucherInput, db: Session = Depends(get_db),
                 user: User = Depends(voucher_manager)):
    voucher = owned_vouchers(db, user).filter(Voucher.id == voucher_id).first()
    if not voucher:
        raise HTTPException(404, "Không tìm thấy mã giảm giá.")
    return save_voucher(db, voucher, req)


@router.get("/vouchers")
def available_vouchers(items: str = Query(max_length=16000), db: Session = Depends(get_db),
                       user: User = Depends(buyer_only)):
    try:
        cart = TypeAdapter(list[CartItemInput]).validate_json(items)
    except ValidationError:
        raise HTTPException(422, "Giỏ hàng không hợp lệ.")
    totals = merchandise_totals(group_cart_items(db, cart))
    result = []
    for voucher in db.query(Voucher).filter(Voucher.active.is_(True)).order_by(Voucher.code):
        subtotal = sum(totals.values()) if voucher.scope == "PLATFORM" else totals.get(voucher.shop_id)
        if subtotal is None:
            continue
        try:
            discount = discount_for(db, voucher, user.id, subtotal)
        except HTTPException:
            continue
        result.append({"code": voucher.code, "scope": voucher.scope, "shop_id": voucher.shop_id,
                       "discount": discount})
    return result


@router.post("/vouchers/preview")
def preview_vouchers(req: VoucherSelection, db: Session = Depends(get_db), user: User = Depends(buyer_only)):
    totals = merchandise_totals(group_cart_items(db, req.items))
    shop, platform, _, _ = plan_discounts(db, user.id, req, totals)
    return {"shop_discounts": shop, "platform_discounts": platform,
            "shop_discount": sum(shop.values()), "platform_discount": sum(platform.values()),
            "discount": sum(shop.values()) + sum(platform.values()), "subtotal": sum(totals.values())}
