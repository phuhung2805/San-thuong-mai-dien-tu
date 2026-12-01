import json
import re
from types import SimpleNamespace
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, HTTPException, Response
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import or_, func
from app.database import get_db
from app.models import Category, Product, Shop, ShopStatus, Order, Package, Review, User, UserRole
from app.modules.discovery.availability import public_products
from app.modules.auth.dependencies import get_current_user
from app.schemas import ProductResponse, ProductDetailResponse, ShopDetail
from app.modules.order.service import calculate_haversine_distance
from app.modules.discovery.privacy import mask_phone_number, mask_street_address
from app.modules.review.router import review_response
from app.textsearch import contains

router = APIRouter(prefix="/api/discovery", tags=["Module 7: Discovery & Privacy Masking"])

def parse_images_list(raw_images: Optional[str]) -> List[str]:
    if not raw_images:
        return []
    raw = raw_images.strip()
    if raw.startswith("[") and raw.endswith("]"):
        try:
            return [url.strip() for url in json.loads(raw) if isinstance(url, str) and url.strip()]
        except json.JSONDecodeError:
            pass
    return [url.strip() for url in raw.split(",") if url.strip()]

def discount_percent(product: Product, price: float) -> int:
    if not product.original_price or product.original_price <= price:
        return 0
    return round((1 - price / product.original_price) * 100)

def shop_location(address: Optional[str]) -> Optional[str]:
    """The province or city: the last part of the address, without its administrative prefix."""
    if not address:
        return None
    return re.sub(r"^(Tỉnh|TP\.|Thành phố)\s*", "", address.split(",")[-1].strip())

@router.get("/categories")
def get_all_categories(db: Session = Depends(get_db)):
    """Get list of distinct categories for filtering"""
    rows = public_products(db).with_entities(Product.category).distinct().all()
    return [r[0] for r in rows if r[0]]

@router.get("/category-tree")
def get_category_tree(db: Session = Depends(get_db)):
    rows = db.query(Category).order_by(Category.name).all()
    return [{"id": root.id, "name": root.name, "children": [
        {"id": child.id, "name": child.name} for child in rows if child.parent_id == root.id
    ]} for root in rows if root.parent_id is None]

@router.get("/shops")
def list_shops(db: Session = Depends(get_db)):
    return [{"id": row.id, "shop_name": row.shop_name}
            for row in db.query(Shop.id, Shop.shop_name).filter(Shop.status == ShopStatus.ACTIVE).order_by(Shop.shop_name)]


def available_stock(product):
    return sum(variant.stock for variant in product.variants) if product.variants else product.stock_quantity

@router.get("/suggestions")
def get_search_suggestions(
    q: str = Query(..., min_length=1, description="Prefix or keyword to search"),
    db: Session = Depends(get_db)
):
    """
    Module 7: Autocomplete keyword search suggestions with debouncing.
    """
    # 1. Product name suggestions
    products = public_products(db).with_entities(Product.name, Product.id).filter(contains(Product.name, q)).limit(8).all()
    # 2. Categories
    categories = public_products(db).with_entities(Product.category).filter(contains(Product.category, q)).distinct().limit(4).all()
    # 3. Shops
    shops = db.query(Shop.shop_name, Shop.id).filter(
        Shop.status == ShopStatus.ACTIVE, contains(Shop.shop_name, q)
    ).limit(4).all()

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
    category_id: Optional[int] = Query(None, ge=1),
    shop_id: Optional[int] = Query(None, description="Only products from this shop"),
    on_sale: bool = Query(False, description="Only discounted products that are in stock"),
    min_price: Optional[float] = Query(None, description="Min price"),
    max_price: Optional[float] = Query(None, description="Max price"),
    min_rating: Optional[float] = Query(None, ge=0, le=5),
    in_stock: bool = False,
    buyer_lat: Optional[float] = Query(None, description="Buyer latitude for geo-sorting"),
    buyer_lon: Optional[float] = Query(None, description="Buyer longitude for geo-sorting"),
    sort_by: Optional[str] = Query("distance", description="distance, price_asc, price_desc, sold_desc, rating_desc, discount_desc"),
    page: Optional[int] = Query(None, ge=1, description="Page number (1-based)"),
    limit: Optional[int] = Query(None, ge=1, le=500, description="Items per page"),
    db: Session = Depends(get_db)
):
    query = public_products(db).options(
        joinedload(Product.shop), selectinload(Product.variants)
    )

    if q and q.strip():
        query = query.filter(
            or_(
                contains(Product.name, q),
                contains(Product.description, q),
                contains(Shop.shop_name, q),
            )
        )
    if category and category != "ALL":
        query = query.filter(
            or_(
                Product.category == category,
                Product.category.ilike(f"%{category}%"),
                Product.category_id.in_(db.query(Category.id).filter(Category.name == category)),
            )
        )
    if shop_id is not None:
        query = query.filter(Product.shop_id == shop_id)
    if category_id is not None:
        query = query.filter(or_(Product.category_id == category_id, Product.category_id.in_(
            db.query(Category.id).filter(Category.parent_id == category_id)
        )))

    products = query.order_by(Product.id.desc() if sort_by == "newest" else Product.id.asc()).all()

    # Pre-aggregate review stats in 1 single query instead of N queries
    review_stats = db.query(
        Review.product_id,
        func.avg(Review.rating).filter(Review.moderation_status == "PUBLIC"),
        func.count(Review.id).filter(Review.moderation_status == "PUBLIC")
    ).group_by(Review.product_id).all()
    review_map = {r[0]: (float(r[1]) if r[1] else 0.0, int(r[2]) if r[2] else 0) for r in review_stats}

    results = []
    for p in products:
        shop = p.shop
        dist = None
        if buyer_lat is not None and buyer_lon is not None and shop and shop.latitude and shop.longitude:
            dist = calculate_haversine_distance(buyer_lat, buyer_lon, shop.latitude, shop.longitude)

        rev_data = review_map.get(p.id)
        if rev_data is not None:
            avg_rating = round(rev_data[0], 1)
            review_count = rev_data[1]
        else:
            base_r = getattr(p, 'rating', 4.8)
            avg_rating = round(float(base_r if base_r else 4.8), 1)
            review_count = max(1, (p.sold_count or 0) // 8)

        images_list = parse_images_list(p.images)
        if min_rating is not None and avg_rating < min_rating:
            continue
        stock = available_stock(p)
        if in_stock and stock == 0:
            continue
        options = [(v.price, v.stock) for v in p.variants] or [(p.price, stock)]
        matching_prices = [
            price for price, option_stock in options
            if (min_price is None or price >= min_price) and (max_price is None or price <= max_price)
            and (not in_stock or option_stock > 0)
        ]
        if not matching_prices:
            continue
        price = min(matching_prices)
        # Keep only what filtering and sorting need; the full response is built for the requested page only.
        results.append(SimpleNamespace(
            product=p, shop=shop, price=price, discount_percent=discount_percent(p, price), stock_quantity=stock,
            sold_count=p.sold_count or 0, distance_km=dist, avg_rating=avg_rating, review_count=review_count,
            images_list=images_list,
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

    def build(r):
        p, shop = r.product, r.shop
        return ProductResponse(
            id=p.id, shop_id=p.shop_id, name=p.name, description=p.description, price=r.price,
            original_price=p.original_price, discount_percent=r.discount_percent, stock_quantity=r.stock_quantity,
            sold_count=r.sold_count, category=p.category, category_id=p.category_id, variants=p.variants,
            images=p.images, images_list=r.images_list, shop_name=shop.shop_name if shop else None,
            shop_location=shop_location(shop.address) if shop else None, distance_km=r.distance_km,
            avg_rating=r.avg_rating, review_count=r.review_count, low_stock_warning=(r.stock_quantity <= 5),
        )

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
        return [build(r) for r in results[start_idx:end_idx]]

    return [build(r) for r in results]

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
                "variant_id": it.variant_id,
                "variant_name": it.variant_name,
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
    shop = db.query(Shop).filter(Shop.id == shop_id, Shop.status == ShopStatus.ACTIVE).first()
    if not shop:
        raise HTTPException(status_code=404, detail="Gian hàng không tồn tại")

    product_count, total_sold, avg_rating = public_products(db).filter(Product.shop_id == shop_id).with_entities(
        func.count(Product.id), func.coalesce(func.sum(Product.sold_count), 0), func.avg(Product.rating)
    ).one()

    return {
        "id": shop.id,
        "shop_name": shop.shop_name,
        "description": shop.description,
        "logo": shop.logo,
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
    product = public_products(db).options(joinedload(Product.shop)).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Sản phẩm không tồn tại")

    shop = product.shop
    dist = None
    if buyer_lat is not None and buyer_lon is not None and shop and shop.latitude and shop.longitude:
        dist = calculate_haversine_distance(buyer_lat, buyer_lon, shop.latitude, shop.longitude)

    # Fetch reviews
    reviews_query = db.query(Review).filter(Review.product_id == product.id)
    reviews_data = reviews_query.options(joinedload(Review.buyer)).filter(
        Review.moderation_status == "PUBLIC"
    ).order_by(Review.created_at.desc()).all()
    review_responses = []
    total_rating = 0.0
    for r in reviews_data:
        total_rating += r.rating
        review_responses.append(review_response(r))

    review_count = len(review_responses)
    if review_count > 0:
        average_rating = round(total_rating / review_count, 1)
    elif reviews_query.first():
        average_rating = 0.0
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
    price = min((variant.price for variant in product.variants), default=product.price)
    category = db.get(Category, product.category_id) if product.category_id else None

    return ProductDetailResponse(
        id=product.id,
        shop_id=product.shop_id,
        name=product.name,
        description=product.description,
        price=price,
        original_price=product.original_price,
        discount_percent=discount_percent(product, price),
        shop_location=shop_location(shop.address) if shop else None,
        stock_quantity=available_stock(product),
        sold_count=product.sold_count or 0,
        category=product.category,
        category_id=product.category_id,
        subcategory=category.name if category and category.parent_id is not None else None,
        variants=product.variants,
        images=product.images,
        images_list=images_list,
        shop_info=shop_info,
        distance_km=dist,
        average_rating=average_rating,
        review_count=review_count,
        low_stock_warning=(available_stock(product) <= 5),
        reviews=review_responses
    )
