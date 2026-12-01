import json
import re
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, Response
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func
from app.database import get_db
from app.models import (
    AuditLog, Category, ProductVariant, User, Shop, ShopStatus, Product, Order, OrderItem, Package, UserRole,
    Review, ProductQuestion, ContentReport, StockChange,
)
from app.schemas import ProductCreate, ProductResponse, ShopResponse, VariantEdit, VariantInput, VariantResponse
from app.modules.shop.inputs import ProfileEdit, ProductEdit, RejectInput, StockEdit, VisibilityEdit
from app.modules.discovery.categories import subcategory_name
from app.modules.discovery.router import available_stock, discount_percent, parse_images_list
from app.modules.order.service import begin_order_write, cancel_order_and_refund
from app.modules.escrow.service import release_due_escrows
from app.uploads import save_image_upload
from app.modules.auth.dependencies import require_role
from app.modules.shop.service import (
    get_or_create_shop_for_user, pack_order_and_generate_qr, confirm_shop_order, order_groups, seller_stats,
)

router = APIRouter(prefix="/api/shop", tags=["Module 2: Seller & Anti-Tamper QR"])
shop_only = require_role([UserRole.SHOP])


@router.get("/profile", response_model=ShopResponse)
def get_shop_profile(
    current_user: User = Depends(shop_only),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    return shop


@router.put("/profile", response_model=ShopResponse)
def edit_shop_profile(req: ProfileEdit, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    shop = get_or_create_shop_for_user(db, user)
    fields = req.model_dump(exclude_unset=True)
    if any(key in fields and fields[key] is None for key in ("shop_name", "address")):
        raise HTTPException(422, "Tên và địa chỉ gian hàng không được để trống.")
    if req.logo and not re.fullmatch(rf"/static/uploads/shop-logo-{user.id}-[a-f0-9]{{32}}\.(jpg|png|webp)", req.logo):
        raise HTTPException(422, "Vui lòng tải logo của gian hàng lên trước.")
    for key, value in fields.items():
        setattr(shop, key, value)
    db.commit()
    return shop


@router.post("/profile/resubmit", response_model=ShopResponse)
def resubmit_shop_profile(db: Session = Depends(get_db), user: User = Depends(shop_only)):
    begin_order_write(db)
    shop = db.query(Shop).filter(Shop.owner_id == user.id).with_for_update().first()
    if shop is None:
        raise HTTPException(404, "Không tìm thấy gian hàng.")
    if shop.status != ShopStatus.REJECTED:
        raise HTTPException(409, "Chỉ có thể gửi lại hồ sơ đã bị từ chối.")
    shop.status = ShopStatus.PENDING
    shop.reject_reason = None
    db.add(AuditLog(event_type="SHOP_RESUBMITTED", user_id=user.id, details=json.dumps({
        "shop_id": shop.id, "shop_name": shop.shop_name,
        "old_status": ShopStatus.REJECTED, "new_status": ShopStatus.PENDING,
    }, ensure_ascii=False)))
    db.commit()
    return shop


@router.post("/profile/logo")
async def upload_logo(file: UploadFile = File(...), user: User = Depends(shop_only)):
    return await save_image_upload(file, prefix=f"shop-logo-{user.id}-")


@router.get("/stats")
def get_shop_stats(db: Session = Depends(get_db), user: User = Depends(shop_only)):
    release_due_escrows(db)
    return seller_stats(db, get_or_create_shop_for_user(db, user).id)


def product_response(product, shop_name, avg_rating=0.0, review_count=0):
    stock = available_stock(product)
    return ProductResponse(
        id=product.id, shop_id=product.shop_id, name=product.name, description=product.description,
        price=product.price, original_price=product.original_price, discount_percent=discount_percent(product, product.price),
        stock_quantity=stock, sold_count=product.sold_count or 0, category=product.category,
        category_id=product.category_id, variants=product.variants, is_visible=product.is_visible,
        images=product.images, images_list=parse_images_list(product.images), shop_name=shop_name,
        avg_rating=avg_rating, review_count=review_count, low_stock_warning=stock <= 5,
    )

@router.get("/products", response_model=List[ProductResponse])
def get_shop_products(
    low_stock_only: bool = Query(False, description="Filter only products with stock <= 5"),
    current_user: User = Depends(require_role([UserRole.SHOP, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    query = db.query(Product).options(selectinload(Product.variants)).filter(Product.shop_id == shop.id)

    products = query.order_by(Product.id.desc()).all()
    res = []
    for p in products:
        stock = available_stock(p)
        if low_stock_only and stock > 5:
            continue
        # Calculate rating
        rating_stats = db.query(func.avg(Review.rating), func.count(Review.id)).filter(
            Review.product_id == p.id, Review.moderation_status == "PUBLIC"
        ).first()
        avg_rating = round(float(rating_stats[0]), 1) if rating_stats[0] else 0.0
        review_count = int(rating_stats[1]) if rating_stats[1] else 0

        res.append(product_response(p, shop.shop_name, avg_rating, review_count))
    return res

@router.post("/products", response_model=ProductResponse)
def create_product(
    req: ProductCreate,
    current_user: User = Depends(require_role([UserRole.SHOP])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    begin_order_write(db)
    product = Product(
        shop_id=shop.id,
        name=req.name,
        description=req.description,
        price=req.price,
        original_price=req.original_price,
        is_visible=req.is_visible,
        stock_quantity=req.stock_quantity,
        sold_count=0,
        category=req.category,
        images=req.images
    )
    set_category(db, product, req.category_id, parent_name=req.category)
    db.add(product)
    db.commit()
    return product_response(product, shop.shop_name)


def set_category(db, product, category_id, *, parent_name=None):
    if category_id is None:
        parent = db.query(Category).filter_by(parent_id=None, name=product.category).first()
        if parent is None:
            raise HTTPException(400, "Vui lòng chọn danh mục có trong cây danh mục.")
        inferred = subcategory_name(parent.name, product.name)
        child = db.query(Category).filter_by(parent_id=parent.id, name=inferred).first()
        product.category_id = child.id if child else parent.id
        return
    child = db.get(Category, category_id)
    parent = db.get(Category, child.parent_id) if child and child.parent_id is not None else None
    if parent is None or parent.parent_id is not None:
        raise HTTPException(400, "Vui lòng chọn danh mục con.")
    if parent_name is not None and parent.name != parent_name:
        raise HTTPException(400, "Danh mục con không thuộc danh mục đã chọn.")
    product.category = parent.name
    product.category_id = child.id


def owned_product(db, user, product_id, *, write=False):
    if write:
        begin_order_write(db)
    query = db.query(Product).filter(Product.id == product_id, Product.shop.has(Shop.owner_id == user.id))
    product = (query.with_for_update() if write else query).first()
    if product is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm của gian hàng.")
    return product


@router.put("/products/{product_id}", response_model=ProductResponse)
def edit_product(product_id: int, req: ProductEdit, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    product = owned_product(db, user, product_id, write=True)
    fields = req.model_dump(exclude_unset=True, exclude={"category_id"})
    if any(key in fields and fields[key] is None for key in ("name", "price", "category")):
        raise HTTPException(422, "Tên, giá và danh mục không được để trống.")
    if isinstance(req.images, list):
        fields["images"] = json.dumps(req.images, ensure_ascii=False)
    for key, value in fields.items():
        setattr(product, key, value)
    if "category_id" in req.model_fields_set or "category" in fields:
        set_category(db, product, req.category_id, parent_name=req.category)
    db.commit()
    return product_response(product, product.shop.shop_name)


@router.patch("/products/{product_id}/visibility", response_model=ProductResponse)
def edit_visibility(product_id: int, req: VisibilityEdit, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    product = owned_product(db, user, product_id, write=True)
    product.is_visible = req.is_visible
    db.commit()
    return product_response(product, product.shop.shop_name)


@router.patch("/products/{product_id}/stock", response_model=ProductResponse)
def edit_stock(product_id: int, req: StockEdit, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    product = owned_product(db, user, product_id, write=True)
    if req.variant_id is not None:
        query = db.query(ProductVariant).filter(ProductVariant.id == req.variant_id, ProductVariant.product_id == product.id)
        variant = query.with_for_update().first()
        if variant is None:
            raise HTTPException(404, "Không tìm thấy phân loại của sản phẩm.")
        stock, previous = ProductVariant.stock, variant.stock
    else:
        if product.variants:
            raise HTTPException(400, "Vui lòng chọn phân loại cần cập nhật tồn kho.")
        query = db.query(Product).filter(Product.id == product.id)
        stock, previous = Product.stock_quantity, product.stock_quantity
    value = stock + req.delta if req.delta is not None else req.stock_quantity
    if req.delta is not None:
        # Bound the input column before adding, including on databases with 32-bit integers.
        query = query.filter(stock >= -req.delta, stock <= 2_147_483_647 - max(req.delta, 0))
    if not query.update({stock: value}, synchronize_session=False):
        raise HTTPException(409, "Số lượng sau điều chỉnh nằm ngoài giới hạn tồn kho.")
    delta = req.delta if req.delta is not None else req.stock_quantity - previous
    db.add(StockChange(product_id=product.id, variant_id=req.variant_id, delta=delta, reason=req.reason, user_id=user.id))
    db.commit()
    return product_response(product, product.shop.shop_name)


@router.get("/products/{product_id}/stock-history")
def get_stock_history(product_id: int, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    product = owned_product(db, user, product_id)
    rows = db.query(StockChange).filter(StockChange.product_id == product.id).order_by(StockChange.id.desc()).limit(100)
    return [{"variant_id": row.variant_id, "delta": row.delta, "reason": row.reason,
             "user_id": row.user_id, "created_at": row.created_at} for row in rows]


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    product = owned_product(db, user, product_id, write=True)
    if db.query(OrderItem.id).filter(OrderItem.product_id == product.id).first():
        raise HTTPException(409, "Sản phẩm đã có đơn hàng. Vui lòng ẩn sản phẩm thay vì xóa.")
    for model, target in ((ProductQuestion, "question"), (Review, "review")):
        rows = db.query(model).filter(model.product_id == product.id)
        db.query(ContentReport).filter(
            ContentReport.target_type == target, ContentReport.target_id.in_(rows.with_entities(model.id))
        ).delete(synchronize_session=False)
        rows.delete(synchronize_session=False)
    db.query(StockChange).filter(StockChange.product_id == product.id).delete(synchronize_session=False)
    db.delete(product)
    db.commit()
    return Response(status_code=204)


def save_variant(db, user, product_id, req, variant_id=None):
    product = owned_product(db, user, product_id, write=True)
    if variant_id is None:
        variant = ProductVariant(product_id=product.id)
        db.add(variant)
    else:
        variant = db.get(ProductVariant, variant_id)
        if not variant or variant.product_id != product.id:
            raise HTTPException(404, "Không tìm thấy phân loại.")
        if req.expected_stock is not None and variant.stock != req.expected_stock:
            raise HTTPException(409, "Tồn kho vừa thay đổi. Vui lòng mở lại phân loại để cập nhật.")
    for key, value in req.model_dump(exclude={"expected_stock"}).items():
        setattr(variant, key, value.strip() if isinstance(value, str) else value)
    if not variant.name or not variant.sku:
        raise HTTPException(422, "Tên phân loại và SKU không được để trống.")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "SKU đã tồn tại trong sản phẩm này.")
    return variant


@router.post("/products/{product_id}/variants", response_model=VariantResponse)
def create_variant(product_id: int, req: VariantInput, db: Session = Depends(get_db),
                   user: User = Depends(require_role([UserRole.SHOP]))):
    return save_variant(db, user, product_id, req)


@router.put("/products/{product_id}/variants/{variant_id}", response_model=VariantResponse)
def edit_variant(product_id: int, variant_id: int, req: VariantEdit, db: Session = Depends(get_db),
                 user: User = Depends(require_role([UserRole.SHOP]))):
    return save_variant(db, user, product_id, req, variant_id)

@router.post("/upload-image")
async def upload_product_image(
    file: UploadFile = File(...),
    current_user: User = Depends(require_role([UserRole.SHOP, UserRole.ADMIN, UserRole.BUYER]))
):
    """
    Module 2 & 8: Multi-image file upload endpoint for product catalog or dispute evidence.
    """
    return await save_image_upload(file)

@router.get("/orders")
def get_shop_orders(
    status: Optional[str] = None,
    current_user: User = Depends(require_role([UserRole.SHOP])),
    db: Session = Depends(get_db)
):
    release_due_escrows(db)
    shop = get_or_create_shop_for_user(db, current_user)
    orders = db.query(Order).filter(Order.shop_id == shop.id)
    if status:
        condition = order_groups().get(status)
        orders = orders.filter(condition if condition is not None else Order.status == status)
    orders = orders.order_by(Order.created_at.desc()).all()
    results = []
    for ord in orders:
        pkg = db.query(Package).filter(Package.order_id == ord.id).first()
        results.append({
            "id": ord.id,
            "buyer_id": ord.buyer_id,
            "shop_id": ord.shop_id,
            "total_amount": ord.total_amount,
            "shipping_fee": ord.shipping_fee,
            "final_amount": ord.final_amount,
            "shop_discount": ord.shop_discount,
            "platform_discount": ord.platform_discount,
            "status": ord.status,
            "confirmed_at": ord.confirmed_at,
            "shipping_address": ord.shipping_address,
            "masked_phone": ord.masked_phone,
            "payment_method": ord.payment_method,
            "created_at": ord.created_at.isoformat(),
            "items": [
                {"id": it.id, "product_id": it.product_id, "product_name": it.product.name if it.product else None,
                 "quantity": it.quantity, "unit_price": it.unit_price,
                 "variant_id": it.variant_id, "variant_name": it.variant_name}
                for it in ord.items
            ],
            "package": {
                "id": pkg.id,
                "status": pkg.status,
                "qr_code_data": pkg.qr_code_data,
                "qr_image_base64": pkg.qr_image_base64,
                "created_at": pkg.created_at.isoformat()
            } if pkg else None
        })
    return results


@router.post("/orders/{order_id}/confirm")
def confirm_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    return confirm_shop_order(db, get_or_create_shop_for_user(db, user), order_id)


@router.post("/orders/{order_id}/reject")
def reject_order(order_id: int, req: RejectInput, db: Session = Depends(get_db), user: User = Depends(shop_only)):
    return cancel_order_and_refund(db, order_id, user, f"Gian hàng từ chối: {req.reason}", seller_rejection=True)

@router.post("/orders/{order_id}/pack")
def pack_order(
    order_id: int,
    current_user: User = Depends(require_role([UserRole.SHOP])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    package, order = pack_order_and_generate_qr(db, shop, order_id)
    return {
        "message": "Order packed successfully. Anti-tamper QR generated.",
        "package_id": package.id,
        "order_id": order.id,
        "status": order.status,
        "qr_code_data": package.qr_code_data,
        "qr_image_base64": package.qr_image_base64
    }
