import os
import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import User, Shop, Product, Order, Package, UserRole, Review
from app.schemas import ProductCreate, ProductResponse, ShopResponse, OrderResponse, PackageResponse
from app.modules.auth.dependencies import require_role
from app.modules.shop.service import get_or_create_shop_for_user, pack_order_and_generate_qr

router = APIRouter(prefix="/api/shop", tags=["Module 2: Seller & Anti-Tamper QR"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

def parse_images_list(raw_images: Optional[str]) -> List[str]:
    if not raw_images:
        return []
    raw = raw_images.strip()
    if raw.startswith("[") and raw.endswith("]"):
        try:
            return json.loads(raw)
        except Exception:
            pass
    return [url.strip() for url in raw.split(",") if url.strip()]

@router.get("/profile", response_model=ShopResponse)
def get_shop_profile(
    current_user: User = Depends(require_role([UserRole.SHOP, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    return shop

@router.get("/products", response_model=List[ProductResponse])
def get_shop_products(
    low_stock_only: bool = Query(False, description="Filter only products with stock <= 5"),
    current_user: User = Depends(require_role([UserRole.SHOP, UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    query = db.query(Product).filter(Product.shop_id == shop.id)
    if low_stock_only:
        query = query.filter(Product.stock_quantity <= 5)

    products = query.order_by(Product.id.desc()).all()
    res = []
    for p in products:
        images_list = parse_images_list(p.images)
        # Calculate rating
        rating_stats = db.query(func.avg(Review.rating), func.count(Review.id)).filter(Review.product_id == p.id).first()
        avg_rating = round(float(rating_stats[0]), 1) if rating_stats[0] else 0.0
        review_count = int(rating_stats[1]) if rating_stats[1] else 0

        res.append(ProductResponse(
            id=p.id,
            shop_id=p.shop_id,
            name=p.name,
            description=p.description,
            price=p.price,
            stock_quantity=p.stock_quantity,
            sold_count=p.sold_count or 0,
            category=p.category,
            images=p.images,
            images_list=images_list,
            shop_name=shop.shop_name,
            avg_rating=avg_rating,
            review_count=review_count,
            low_stock_warning=(p.stock_quantity <= 5)
        ))
    return res

@router.post("/products", response_model=ProductResponse)
def create_product(
    req: ProductCreate,
    current_user: User = Depends(require_role([UserRole.SHOP])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    product = Product(
        shop_id=shop.id,
        name=req.name,
        description=req.description,
        price=req.price,
        stock_quantity=req.stock_quantity,
        sold_count=0,
        category=req.category,
        images=req.images
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    images_list = parse_images_list(product.images)
    return ProductResponse(
        id=product.id,
        shop_id=product.shop_id,
        name=product.name,
        description=product.description,
        price=product.price,
        stock_quantity=product.stock_quantity,
        sold_count=0,
        category=product.category,
        images=product.images,
        images_list=images_list,
        shop_name=shop.shop_name,
        low_stock_warning=(product.stock_quantity <= 5)
    )

@router.post("/upload-image")
async def upload_product_image(
    file: UploadFile = File(...),
    current_user: User = Depends(require_role([UserRole.SHOP, UserRole.ADMIN, UserRole.BUYER]))
):
    """
    Module 2 & 8: Multi-image file upload endpoint for product catalog or dispute evidence.
    """
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
        raise HTTPException(status_code=400, detail="Định dạng file không hỗ trợ. Cho phép: JPG, PNG, WEBP.")

    unique_filename = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)

    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)

    file_url = f"/static/uploads/{unique_filename}"
    return {
        "success": True,
        "filename": unique_filename,
        "url": file_url
    }

@router.get("/orders")
def get_shop_orders(
    current_user: User = Depends(require_role([UserRole.SHOP])),
    db: Session = Depends(get_db)
):
    shop = get_or_create_shop_for_user(db, current_user)
    orders = db.query(Order).filter(Order.shop_id == shop.id).order_by(Order.created_at.desc()).all()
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
            "status": ord.status,
            "shipping_address": ord.shipping_address,
            "masked_phone": ord.masked_phone,
            "payment_method": ord.payment_method,
            "created_at": ord.created_at.isoformat(),
            "items": [{"id": it.id, "product_id": it.product_id, "product_name": it.product.name if it.product else None, "quantity": it.quantity, "unit_price": it.unit_price} for it in ord.items],
            "package": {
                "id": pkg.id,
                "status": pkg.status,
                "qr_code_data": pkg.qr_code_data,
                "qr_image_base64": pkg.qr_image_base64,
                "created_at": pkg.created_at.isoformat()
            } if pkg else None
        })
    return results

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
