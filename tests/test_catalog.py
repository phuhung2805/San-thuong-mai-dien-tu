import hashlib
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.catalog import CATALOG_PATH, CATEGORIES, ELECTRONICS, load_catalog, product_images
from app.database import Base, SessionLocal
from app.demo_features import variant_options
from app.models import Order, OrderItem, OrderStatus, Product, ProductVariant, Review, Shop, User, UserRole, Voucher, VoucherUsage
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
        voucher = db.query(Voucher).filter_by(code="GIAM20K").one()
        assert (voucher.type, voucher.value, voucher.min_order_value) == ("FIXED", 20_000, 150_000)
        assert db.query(Voucher).filter_by(code="FREESHIP").count() == 0


@pytest.mark.parametrize(("title", "expected"), [
    ("Điện thoại Samsung Galaxy S10 đời cũ", {"128 GB", "512 GB"}),
    ("Điện thoại OPPO A57", {"64 GB", "128 GB"}),
    ("Laptop Dell XPS 13 9300", {"SSD 256 GB", "SSD 512 GB"}),
    ("Giày nữ Pampi", {f"EU {size}" for size in range(38, 45)}),
    ("Áo khoác cotton nam màu be", {"S", "M", "L", "XL"}),
])
def test_seed_variant_choices_fit_catalog_products(title, expected):
    entry = next(entry for entry in load_catalog() if entry["name"] == title)
    options = variant_options(Product(name=title, category=entry["category"]))
    assert {option.split(" / ")[-1] for option in options} == expected
    if title.startswith("Laptop"):
        assert all("RAM" in option for option in options)


@pytest.mark.parametrize("legacy_used", [False, True])
def test_demo_refresh_updates_unused_variants_and_only_renames_unused_voucher(legacy_used):
    seed()
    refresh_catalog()
    with SessionLocal.begin() as db:
        phone = db.query(Product).filter(Product.name.contains("Galaxy S10")).one()
        order = db.get(Order, 1)
        buyer_id = order.buyer_id
        protected = ProductVariant(product_id=phone.id, name="Đen / 16 GB", sku=f"DEMO-{phone.id}-1",
                                   price=phone.price, stock=4)
        unused = ProductVariant(product_id=phone.id, name="Bạc / 16 GB", sku=f"DEMO-{phone.id}-2",
                                price=phone.price, stock=8)
        custom = ProductVariant(product_id=phone.id, name="Hàng của shop", sku="CUSTOM",
                                price=phone.price, stock=6)
        legacy = Voucher(code="FREESHIP", scope="PLATFORM", type="FIXED", value=20_000, min_order_value=150_000,
                         starts_at=datetime.utcnow(), ends_at=datetime.utcnow() + timedelta(days=30))
        db.add_all([protected, unused, custom, legacy])
        db.flush()
        item = OrderItem(order_id=order.id, product_id=phone.id, variant_id=protected.id,
                         variant_name=protected.name, shop_id=phone.shop_id, unit_price=protected.price)
        db.add(item)
        if legacy_used:
            db.add(VoucherUsage(voucher_id=legacy.id, user_id=buyer_id))
        db.flush()
        phone_id, voucher_id, item_id = phone.id, legacy.id, item.id
        protected_id, unused_id, custom_id = protected.id, unused.id, custom.id
        initial_price = protected.price

    refresh_catalog(include_demo_features=True)
    with SessionLocal() as db:
        voucher = db.get(Voucher, voucher_id)
        expected_code = "FREESHIP" if legacy_used else "GIAM20K"
        assert (voucher.code, voucher.value, voucher.min_order_value) == (expected_code, 20_000, 150_000)
        assert db.query(Voucher).filter(Voucher.code.in_(("FREESHIP", "GIAM20K"))).count() == 1
        item = db.get(OrderItem, item_id)
        assert (item.variant_id, item.variant_name, item.unit_price) == (protected_id, "Đen / 16 GB", initial_price)
        assert (db.get(ProductVariant, protected_id).name, db.get(ProductVariant, protected_id).stock) == ("Đen / 16 GB", 4)
        assert (db.get(ProductVariant, unused_id).name, db.get(ProductVariant, unused_id).stock) == ("Đen / 128 GB", 8)
        assert db.get(ProductVariant, custom_id).name == "Hàng của shop"
        variants = [(row.id, row.name, row.price, row.stock) for row in db.get(Product, phone_id).variants]
        assert {name.split(" / ")[-1] for row_id, name, _, _ in variants
                if row_id not in {protected_id, custom_id}} == {"128 GB", "512 GB"}

    refresh_catalog(include_demo_features=True)
    with SessionLocal() as db:
        assert [(row.id, row.name, row.price, row.stock) for row in db.get(Product, phone_id).variants] == variants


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

