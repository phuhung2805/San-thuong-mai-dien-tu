import datetime
import json

from app import catalog
from sqlalchemy.orm import selectinload

from app.models import (
    Order, OrderItem, OrderStatus, Product, ProductQuestion, ProductVariant, Review, Shop, User, UserRole,
    Voucher, VoucherUsage,
)
from app.modules.discovery.categories import assign_category, seed_category_tree, subcategory_name


PHONE_OPTIONS = {
    "galaxy s10": (("Đen", "Trắng"), (128, 512)),
    "galaxy s7": (("Đen", "Trắng", "Vàng", "Bạc"), (32,)),
    "galaxy s8": (("Đen", "Bạc", "Xám", "Xanh san hô"), (64,)),
    "iphone 5s": (("Xám", "Bạc"), (16, 32, 64)),
    "iphone 6": (("Xám", "Bạc"), (16, 64, 128)),
    "iphone x": (("Xám", "Bạc"), (64, 256)),
    "iphone 13 pro": (("Xám", "Bạc"), (128, 256, 512)),
    "realme xt": (("Trắng", "Xanh"), (64, 128)),
    "realme x đời": (("Trắng", "Xanh"), (64, 128)),
    "realme c35": (("Đen", "Xanh"), (64, 128)),
    "vivo v9": (("Đen", "Vàng", "Đỏ", "Xanh"), (64,)),
    "vivo s1": (("Xanh", "Đen"), (64, 128)),
    "vivo x21": (("Đen", "Đỏ"), (64, 128)),
    "oppo a57": (("Đen", "Xanh"), (64, 128)),
}

COMPUTER_OPTIONS = {
    "galaxy tab s8+": ("Xám / 128 GB", "Xám / 256 GB"),
    "galaxy tab màu trắng": ("Trắng / 16 GB", "Trắng / 32 GB"),
    "ipad mini 2021": ("Starlight / 64 GB", "Starlight / 256 GB"),
    "matebook x pro": ("8 GB RAM / SSD 256 GB", "16 GB RAM / SSD 512 GB"),
    "xps 13 9300": ("8 GB RAM / SSD 256 GB", "16 GB RAM / SSD 512 GB"),
    "zenbook pro duo": ("16 GB RAM / SSD 512 GB", "32 GB RAM / SSD 1 TB"),
    "yoga 920": ("8 GB RAM / SSD 256 GB", "16 GB RAM / SSD 512 GB"),
}

REFRESHED_VARIANT_CATEGORIES = {"Điện thoại", "Máy tính & Máy tính bảng", "Giày dép", "Váy & Đầm", "Quần áo"}


def seed_product_categories(db):
    categories = seed_category_tree(db)
    products = db.query(Product).order_by(Product.id).all()
    for product in products:
        if product.category_id is None:
            assign_category(db, product, categories)
    db.flush()


def variant_options(product):
    label = subcategory_name(product.category, product.name)
    name = product.name.casefold()
    if label == "Điện thoại":
        for model, (colors, capacities) in PHONE_OPTIONS.items():
            if model in name:
                return [f"{color} / {size} GB" for color in colors for size in capacities]
        if "oppo f19 pro+" in name:
            return [f"{color} / 128 GB{bundle}" for color in ("Đen", "Bạc") for bundle in ("", " / Kèm ốp lưng")]
        if "oppo k1" in name:
            return [f"{color} / {ram} GB RAM / 64 GB" for color in ("Đen", "Xanh") for ram in (4, 6)]
        return []
    if label == "Máy tính & Máy tính bảng":
        return next((options for model, options in COMPUTER_OPTIONS.items() if model in name), ())
    if label == "Giày dép":
        return [f"EU {size}" for size in range(38, 45)]
    if label in {"Váy & Đầm", "Quần áo"}:
        return [f"{color} / {size}" for color in ("Đen", "Xanh") for size in ("S", "M", "L", "XL")]
    if label in {"Túi & Balo", "Ốp lưng"}:
        return ["Đen", "Xanh", "Nâu"]
    if label == "Trang điểm" and "son" in name:
        return ["Đỏ gạch", "Hồng đất", "Cam đào"]
    if label == "Trang điểm" and any(word in name for word in ("phấn", "kem nền", "che khuyết điểm")):
        return ["Tông sáng", "Tông tự nhiên"]
    if label == "Đồng hồ":
        return ["Dây đen", "Dây nâu"]
    if label == "Bóng & Dụng cụ thi đấu":
        if "bóng đá" in name or "bóng rổ" in name:
            return ["Cỡ 5", "Cỡ 7"] if "bóng rổ" in name else ["Cỡ 4", "Cỡ 5"]
    if label == "Chăm sóc da & Tóc" and any(word in name for word in ("dầu gội", "sữa tắm", "sữa dưỡng thể")):
        return ["250 ml", "500 ml"]
    return []


def refresh_seed_variants(db, product, options, used_variant_ids):
    prefix = f"DEMO-{product.id}-"
    seeded = [row for row in product.variants if row.sku.startswith(prefix) and row.sku[len(prefix):].isdigit()]
    if not seeded:
        return
    existing_names = {row.name for row in product.variants}
    missing = iter(option for option in options if option not in existing_names)
    for row in seeded:
        if row.id not in used_variant_ids and row.name not in options:
            name = next(missing, None)
            if name is None:
                break
            row.name = name
    last_sku = max(int(row.sku[len(prefix):]) for row in seeded)
    for number, name in enumerate(missing, start=last_sku + 1):
        db.add(ProductVariant(product_id=product.id, name=name, sku=f"{prefix}{number}", price=product.price, stock=0))


def seed_variants(db, products):
    # Leave historical single-SKU orders and their inventory as they are.
    historical = {row[0] for row in db.query(OrderItem.product_id).join(Order).filter(
        Order.status.notin_([OrderStatus.COMPLETED, OrderStatus.CANCELLED])
    ).distinct()}
    variant_products = set(row[0] for row in db.query(ProductVariant.product_id).distinct())
    used_variant_ids = {row[0] for row in db.query(OrderItem.variant_id).filter(OrderItem.variant_id.isnot(None)).distinct()}
    for product in products:
        if product.id in variant_products:
            if subcategory_name(product.category, product.name) in REFRESHED_VARIANT_CATEGORIES:
                refresh_seed_variants(db, product, variant_options(product), used_variant_ids)
            continue
        if len(variant_products) >= 80 or product.id <= 5 or product.id in historical:
            continue
        options = variant_options(product)
        if not options:
            continue
        per_option, remainder = divmod(product.stock_quantity, len(options))
        for index, option in enumerate(options):
            db.add(ProductVariant(product_id=product.id, name=option, sku=f"DEMO-{product.id}-{index + 1}",
                                  price=product.price if index % 2 == 0 else round(product.price * 1.05, -3),
                                  stock=per_option + (index < remainder)))
        variant_products.add(product.id)


def seed_demo_features(db):
    seed_product_categories(db)
    canonical = {entry["name"] for entry in catalog.load_catalog()}
    products = db.query(Product).options(selectinload(Product.variants)).filter(
        Product.name.in_(canonical)
    ).order_by(Product.id).all()
    seed_variants(db, products)

    now = datetime.datetime.utcnow()
    voucher_rows = [
        ("BINHAN10", None, "PERCENT", 10, 50000, 100000),
        ("GIAM20K", None, "FIXED", 20000, None, 150000),
        ("MUNGMOI", None, "FIXED", 30000, None, 250000),
    ]
    for shop in db.query(Shop).order_by(Shop.id).limit(4):
        voucher_rows.append((f"SHOP{shop.id}5", shop.id, "PERCENT", 5, 40000, 100000))
    codes = {row[0] for row in db.query(Voucher.code)}
    if "FREESHIP" in codes and "GIAM20K" not in codes:
        legacy = db.query(Voucher).filter_by(code="FREESHIP").with_for_update().first()
        if legacy.used_count == 0 and not db.query(VoucherUsage.id).filter_by(voucher_id=legacy.id).first():
            legacy.code = "GIAM20K"
        codes.add("GIAM20K")  # Keep the used legacy voucher as the only copy of this offer.
    for code, shop_id, kind, value, maximum, minimum in voucher_rows:
        if code in codes:
            continue
        db.add(Voucher(code=code, shop_id=shop_id, scope="SHOP" if shop_id else "PLATFORM",
                       type=kind, value=value, max_discount=maximum, min_order_value=minimum,
                       starts_at=now - datetime.timedelta(days=1), ends_at=now + datetime.timedelta(days=365),
                       usage_limit=500, per_user_limit=3))

    buyer = db.query(User).filter_by(email="buyer@customer.vn", role=UserRole.BUYER).first()
    if buyer:
        answered = (
            ("Đóng gói sản phẩm như thế nào ạ?", "Shop bọc bảo vệ sản phẩm và niêm phong kiện trước khi giao."),
            ("Mình có thể xem tình trạng đơn ở đâu?", "Bạn vào mục Đơn mua để theo dõi tình trạng giao hàng."),
            ("Có thể mua nhiều món cùng lúc không?", "Bạn có thể chọn số lượng còn trong kho rồi thêm vào giỏ."),
        )
        for product, (question, answer) in zip(products, answered):
            if not db.query(ProductQuestion.id).filter_by(product_id=product.id, question=question).first():
                db.add(ProductQuestion(product_id=product.id, buyer_id=buyer.id, question=question, answer=answer))

    reviews = db.query(Review).join(Order).filter(
        Order.status == OrderStatus.COMPLETED, Review.is_verified_purchase.is_(True)
    ).order_by(Review.id).limit(6)
    for review in reviews:
        if not review.media_urls and review.product:
            images = catalog.product_images(review.product.images)
            if images:
                review.media_urls = json.dumps(images[:1])
    db.flush()
