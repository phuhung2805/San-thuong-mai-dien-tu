import hashlib

from sqlalchemy import select, update

from app.catalog import CATALOG_PATH, CATEGORIES, ELECTRONICS, load_catalog, product_images
from app.database import Base, SessionLocal
from app.models import Order, OrderItem, OrderStatus, Product, Review, Shop, User, UserRole
from refresh_catalog import refresh_catalog
from seed_data import seed
from seed_extra import seed_extra

APP_DIR = CATALOG_PATH.parents[1] / "app"


def _assert_catalog(db):
    products = db.scalars(select(Product)).all()
    entries = {entry["name"]: entry for entry in load_catalog()}
    assert len(products) == len(entries)
    assert {product.name for product in products} == set(entries)
    assert {product.category for product in products} == set(CATEGORIES)
    used_urls, used_hashes = set(), set()
    for product in products:
        entry = entries[product.name]
        assert product.category == entry["category"]
        assert product.price == entry["price"] > 0
        assert product.price % 1000 == 0
        assert product.original_price == entry["original_price"]
        if product.original_price is not None:
            assert 0.10 <= 1 - product.price / product.original_price <= 0.40
        images = product_images(product.images)
        assert images == entry["images"] and images
        for url in images:
            assert url.startswith("/static/catalog/")
            photo = APP_DIR / url.lstrip("/")
            assert photo.is_file()
            digest = hashlib.sha256(photo.read_bytes()).digest()
            assert url not in used_urls and digest not in used_hashes
            used_urls.add(url)
            used_hashes.add(digest)


def _snapshot(db, *, include_products):
    return {
        table.name: db.execute(select(table).order_by(*table.primary_key.columns)).all()
        for table in Base.metadata.sorted_tables
        if include_products or table is not Product.__table__
    }


def test_offline_catalog_after_base_and_extra_seed():
    seed()
    seed_extra()
    with SessionLocal() as db:
        _assert_catalog(db)
        orders = db.scalars(select(Order).where(Order.id.in_((1, 2))).order_by(Order.id)).all()
        assert [order.status for order in orders] == [OrderStatus.PACKED, OrderStatus.IN_TRANSIT]
        assert {order.buyer.email for order in orders} == {"buyer@customer.vn"}


def test_refresh_replaces_duplicate_listings_and_preserves_order_and_review_rows():
    seed()
    with SessionLocal.begin() as db:
        db.execute(update(Product).values(
            name="Sản phẩm mẫu bị trùng",
            description="Mô tả cũ",
            images="https://example.invalid/old-photo.jpg",
            price=123000,
        ))
        order = db.get(Order, 1)
        reviewed = db.get(Product, 1)
        db.add(Review(product_id=reviewed.id, buyer_id=order.buyer_id, order_id=order.id,
                      rating=5, comment="Đánh giá cần được giữ lại."))
        owner = User(email="catalog-shop@example.com", full_name="Chủ cửa hàng",
                     role=UserRole.SHOP, password_hash="unused")
        custom_shop = Shop(owner=owner, shop_name="Tiệm của người dùng",
                           address="Hà Nội", shop_secret="test-shop-secret")
        db.add(custom_shop)
        db.flush()
        custom_shop_id = custom_shop.id
        reviewed_id = reviewed.id
        protected = {item.product_id for item in db.scalars(select(OrderItem))}
        assert reviewed_id not in protected
        original = _snapshot(db, include_products=False)

    result = refresh_catalog()
    assert result["updated"] == len(protected) + 1
    assert result["deleted"] > 0 and result["inserted"] > 0
    with SessionLocal() as db:
        _assert_catalog(db)
        assert _snapshot(db, include_products=False) == original
        for product_id in protected | {reviewed_id}:
            assert db.get(Product, product_id).category == ELECTRONICS
        assert db.get(Shop, custom_shop_id).products
        refreshed = _snapshot(db, include_products=True)

    assert refresh_catalog() == {"updated": 0, "deleted": 0, "inserted": 0}
    with SessionLocal() as db:
        assert _snapshot(db, include_products=True) == refreshed

