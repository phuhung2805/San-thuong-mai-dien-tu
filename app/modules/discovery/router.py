import json
import re
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, HTTPException, Response
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func
from app.database import get_db
from app.models import Product, Shop, Order, Package, Review, User, UserRole
from app.modules.auth.dependencies import get_current_user
from app.schemas import ProductResponse, ProductDetailResponse, ShopDetail, ReviewResponse
from app.modules.order.service import calculate_haversine_distance
from app.modules.discovery.privacy import mask_phone_number, mask_street_address

router = APIRouter(prefix="/api/discovery", tags=["Module 7: Discovery & Privacy Masking"])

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

def discount_percent(product: Product) -> int:
    if not product.original_price or product.original_price <= product.price:
        return 0
    return round((1 - product.price / product.original_price) * 100)

def shop_location(address: Optional[str]) -> Optional[str]:
    """The province or city: the last part of the address, without its administrative prefix."""
    if not address:
        return None
    return re.sub(r"^(Tỉnh|TP\.|Thành phố)\s*", "", address.split(",")[-1].strip())

@router.get("/categories")
def get_all_categories(db: Session = Depends(get_db)):
    """Get list of distinct categories for filtering"""
    rows = db.query(Product.category).distinct().all()
    return [r[0] for r in rows if r[0]]

@router.get("/suggestions")
def get_search_suggestions(
    q: str = Query(..., min_length=1, description="Prefix or keyword to search"),
    db: Session = Depends(get_db)
):
    """
    Module 7: Autocomplete keyword search suggestions with debouncing.
    """
    keyword = f"%{q.strip()}%"
    
    # 1. Product name suggestions
    products = db.query(Product.name, Product.id).filter(Product.name.ilike(keyword)).limit(8).all()
    # 2. Categories
    categories = db.query(Product.category).filter(Product.category.ilike(keyword)).distinct().limit(4).all()
    # 3. Shops
    shops = db.query(Shop.shop_name, Shop.id).filter(Shop.shop_name.ilike(keyword)).limit(4).all()

    suggestions = []
    for p in products:
        suggestions.append({"text": p[0], "type": "product", "id": p[1]})
    for c in categories:
        suggestions.append({"text": c[0], "type": "category", "id": None})
    for s in shops:
        suggestions.append({"text": s[0], "type": "shop", "id": s[1]})

    return suggestions

@router.get("/products", response_model=List[ProductResponse])
def search_and_discover_products(
    response: Response,
    q: Optional[str] = Query(None, description="Search keyword"),
    category: Optional[str] = Query(None, description="Category filter"),
    shop_id: Optional[int] = Query(None, description="Only products from this shop"),
    on_sale: bool = Query(False, description="Only discounted products that are in stock"),
    min_price: Optional[float] = Query(None, description="Min price"),
    max_price: Optional[float] = Query(None, description="Max price"),
    buyer_lat: Optional[float] = Query(None, description="Buyer latitude for geo-sorting"),
    buyer_lon: Optional[float] = Query(None, description="Buyer longitude for geo-sorting"),
    sort_by: Optional[str] = Query("distance", description="distance, price_asc, price_desc, sold_desc, rating_desc, discount_desc"),
    page: Optional[int] = Query(None, ge=1, description="Page number (1-based)"),
    limit: Optional[int] = Query(None, ge=1, le=500, description="Items per page"),
    db: Session = Depends(get_db)
):
    query = db.query(Product).join(Shop, Product.shop_id == Shop.id).options(joinedload(Product.shop))

    if q:
        query = query.filter(
            or_(
                Product.name.ilike(f"%{q}%"),
                Product.description.ilike(f"%{q}%"),
                Shop.shop_name.ilike(f"%{q}%")
            )
        )
    if category and category != "ALL":
        query = query.filter(
            or_(
                Product.category == category,
                Product.category.ilike(f"%{category}%")
            )
        )
    if shop_id is not None:
        query = query.filter(Product.shop_id == shop_id)
    if min_price is not None:
        query = query.filter(Product.price >= min_price)
    if max_price is not None:
        query = query.filter(Product.price <= max_price)

    products = query.all()

    # Pre-aggregate review stats in 1 single query instead of N queries
    review_stats = db.query(
        Review.product_id,
        func.avg(Review.rating),
        func.count(Review.id)
    ).group_by(Review.product_id).all()
    review_map = {r[0]: (float(r[1]) if r[1] else 0.0, int(r[2]) if r[2] else 0) for r in review_stats}

    results = []
    for p in products:
        shop = p.shop
        dist = None
        if buyer_lat is not None and buyer_lon is not None and shop and shop.latitude and shop.longitude:
            dist = calculate_haversine_distance(buyer_lat, buyer_lon, shop.latitude, shop.longitude)

        rev_data = review_map.get(p.id)
        if rev_data:
            avg_rating = round(rev_data[0], 1)
            review_count = rev_data[1]
        else:
            base_r = getattr(p, 'rating', 4.8)
            avg_rating = round(float(base_r if base_r else 4.8), 1)
            review_count = max(1, (p.sold_count or 0) // 8)

        images_list = parse_images_list(p.images)

        results.append(ProductResponse(
            id=p.id,
            shop_id=p.shop_id,
            name=p.name,
            description=p.description,
            price=p.price,
            original_price=p.original_price,
            discount_percent=discount_percent(p),
            stock_quantity=p.stock_quantity,
            sold_count=p.sold_count or 0,
            category=p.category,
            images=p.images,
            images_list=images_list,
            shop_name=shop.shop_name if shop else None,
            shop_location=shop_location(shop.address) if shop else None,
            distance_km=dist,
            avg_rating=avg_rating,
            review_count=review_count,
            low_stock_warning=(p.stock_quantity <= 5)
        ))

    if on_sale:
        results = [r for r in results if r.discount_percent > 0 and r.stock_quantity > 0]

    # Sort results
    if sort_by == "discount_desc":
        results.sort(key=lambda x: (x.discount_percent, x.sold_count), reverse=True)
    elif sort_by == "distance" and buyer_lat is not None:
        results.sort(key=lambda x: (x.distance_km if x.distance_km is not None else 99999))
    elif sort_by == "price_asc":
        results.sort(key=lambda x: x.price)
    elif sort_by == "price_desc":
        results.sort(key=lambda x: x.price, reverse=True)
    elif sort_by == "sold_desc":
        results.sort(key=lambda x: x.sold_count, reverse=True)
    elif sort_by == "rating_desc":
        results.sort(key=lambda x: x.avg_rating, reverse=True)

    total_count = len(results)
    response.headers["X-Total-Count"] = str(total_count)
    response.headers["Access-Control-Expose-Headers"] = "X-Total-Count, X-Total-Pages, X-Current-Page, X-Page-Size"

    if page is not None and limit is not None:
        total_pages = max(1, (total_count + limit - 1) // limit)
        response.headers["X-Total-Pages"] = str(total_pages)
        response.headers["X-Current-Page"] = str(page)
        response.headers["X-Page-Size"] = str(limit)

        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        return results[start_idx:end_idx]

    return results

@router.get("/waybill/{order_id}")
def generate_privacy_waybill(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Module 7: Standard A6 Shipping Label / Waybill with dynamic Anti-Tamper QR code
    and automatic masking on phone numbers and residential addresses.
    """
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    shop = db.query(Shop).filter(Shop.id == order.shop_id).first()

    # The waybill carries the QR token, so only the shop that prints it (or Admin) may read it.
    is_owner = current_user.role == UserRole.SHOP and shop is not None and shop.owner_id == current_user.id
    if current_user.role != UserRole.ADMIN and not is_owner:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem tem vận đơn này")

    package = db.query(Package).filter(Package.order_id == order.id).first()

    return {
        "waybill_id": f"WB-{order.id:06d}",
        "order_id": order.id,
        "standard_format": "A6_LABEL (105mm x 148mm)",
        "created_at": order.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "sender": {
            "shop_name": shop.shop_name if shop else "Chính Hãng",
            "address": shop.address if shop else "Kho tổng",
        },
        "recipient": {
            "name": order.buyer.full_name if order.buyer else "Khách hàng",
            "masked_phone": mask_phone_number(order.masked_phone or order.buyer.phone or "0912345678"),
            "masked_address": mask_street_address(order.shipping_address)
        },
        "items": [
            {
                "product_name": it.product.name if it.product else f"Sản phẩm #{it.product_id}",
                "quantity": it.quantity,
                "unit_price": it.unit_price
            } for it in order.items
        ],
        "final_amount": order.final_amount,
        "shipping_fee": order.shipping_fee,
        "payment_method": order.payment_method,
        "is_cod": (order.payment_method == "COD"),
        "anti_tamper_qr": {
            "qr_token": package.qr_code_data if package else None,
            "qr_image_base64": package.qr_image_base64 if package else None,
            "security_hash": package.package_token_hash[:16] + "..." if package else None
        }
    }

@router.get("/shops/{shop_id}")
def get_public_shop_profile(shop_id: int, db: Session = Depends(get_db)):
    """Public shop page header. Must never include wallet balance or the HMAC secret."""
    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=404, detail="Gian hàng không tồn tại")

    product_count, total_sold = db.query(
        func.count(Product.id), func.coalesce(func.sum(Product.sold_count), 0)
    ).filter(Product.shop_id == shop_id).one()
    avg_rating = db.query(func.avg(Product.rating)).filter(Product.shop_id == shop_id).scalar()

    return {
        "id": shop.id,
        "shop_name": shop.shop_name,
        "location": shop_location(shop.address),
        "product_count": product_count,
        "total_sold": int(total_sold),
        "avg_rating": round(float(avg_rating), 1) if avg_rating else 0.0
    }

@router.get("/products/{product_id}", response_model=ProductDetailResponse)
def get_product_detail(
    product_id: int,
    buyer_lat: Optional[float] = Query(None, description="Buyer latitude for geo-sorting"),
    buyer_lon: Optional[float] = Query(None, description="Buyer longitude for geo-sorting"),
    db: Session = Depends(get_db)
):
    """
    Get full product details including shop information, images, ratings, and customer reviews.
    """
    product = db.query(Product).options(joinedload(Product.shop)).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Sản phẩm không tồn tại")

    shop = product.shop
    dist = None
    if buyer_lat is not None and buyer_lon is not None and shop and shop.latitude and shop.longitude:
        dist = calculate_haversine_distance(buyer_lat, buyer_lon, shop.latitude, shop.longitude)

    # Fetch reviews
    reviews_data = db.query(Review).options(joinedload(Review.buyer)).filter(Review.product_id == product.id).order_by(Review.created_at.desc()).all()
    review_responses = []
    total_rating = 0.0
    for r in reviews_data:
        total_rating += r.rating
        review_responses.append(ReviewResponse(
            id=r.id,
            product_id=r.product_id,
            buyer_id=r.buyer_id,
            buyer_name=r.buyer.full_name if r.buyer else f"Khách hàng #{r.buyer_id}",
            order_id=r.order_id,
            rating=r.rating,
            comment=r.comment,
            media_urls=r.media_urls,
            is_verified_purchase=r.is_verified_purchase,
            created_at=r.created_at
        ))

    review_count = len(review_responses)
    if review_count > 0:
        average_rating = round(total_rating / review_count, 1)
    else:
        base_r = getattr(product, 'rating', 4.8)
        average_rating = round(float(base_r if base_r else 4.8), 1)
        review_count = max(1, (product.sold_count or 0) // 8)

    shop_info = None
    if shop:
        shop_info = ShopDetail(
            id=shop.id,
            shop_name=shop.shop_name,
            address=shop.address,
            latitude=shop.latitude,
            longitude=shop.longitude,
            commission_rate=shop.commission_rate
        )

    images_list = parse_images_list(product.images)
    if not images_list and product.images:
        images_list = [product.images]

    return ProductDetailResponse(
        id=product.id,
        shop_id=product.shop_id,
        name=product.name,
        description=product.description,
        price=product.price,
        original_price=product.original_price,
        discount_percent=discount_percent(product),
        shop_location=shop_location(shop.address) if shop else None,
        stock_quantity=product.stock_quantity,
        sold_count=product.sold_count or 0,
        category=product.category,
        images=product.images,
        images_list=images_list,
        shop_info=shop_info,
        distance_km=dist,
        average_rating=average_rating,
        review_count=review_count,
        low_stock_warning=(product.stock_quantity <= 5),
        reviews=review_responses
    )
