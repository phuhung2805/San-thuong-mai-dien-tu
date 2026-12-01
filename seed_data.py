import datetime
import secrets
import sys

from app.catalog import CATEGORIES, ESSENTIAL_URLS, assign_products, extra_shop_catalog, load_catalog, product_fields
from app.config import settings
from app.database import engine, SessionLocal, Base
from app.demo_features import seed_product_categories
from app.models import (
    User, Shop, Product, Order, OrderItem, Package, EscrowWallet,
    OrderStatus, PackageStatus, EscrowStatus, UserRole, PaymentMethod,
    AuditLog, OrderStatusHistory, WalletTransaction
)
from app.security import hash_password, generate_package_token

def generate_catalog_products(shops):
    catalog = load_catalog()
    reserved = {entry["name"] for entries in extra_shop_catalog(catalog).values() for entry in entries}
    return list(assign_products(
        (entry for entry in catalog if entry["name"] not in reserved and entry["source_url"] not in ESSENTIAL_URLS),
        shops,
    ))


def seed(db=None):
    if db is not None:
        return _seed(db)

    if settings.IS_PRODUCTION:
        raise RuntimeError("The destructive demo reset is disabled when APP_ENV=production.")
    print(">>> Initializing clean database migration...")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal.begin() as local_db:
        product_count = _seed(local_db)
    print(f"Seed Data Created Successfully with {product_count} Products!")
    print(f"{len(CATEGORIES)} Categories: " + ", ".join(CATEGORIES))


def _seed(db):
    print(">>> Seeding Users (Admin, Shop, Shipper, Buyer & Merchant network)...")
    # 1. Admin
    admin = User(
        email="admin@ecommerce.vn",
        password_hash=hash_password("Password123!"),
        full_name="Quản Trị Viên Hệ Thống",
        phone="0909999999",
        role=UserRole.ADMIN,
        fraud_score=0
    )

    # 2. Shop 1 (TechStore Hanoi)
    shop1_user = User(
        email="shop1@techstore.vn",
        password_hash=hash_password("Password123!"),
        full_name="Nguyễn Văn Shop (TechStore)",
        phone="0901111111",
        role=UserRole.SHOP,
        fraud_score=0
    )

    # 3. Shop 2 (FashionHub Saigon)
    shop2_user = User(
        email="shop2@fashionhub.vn",
        password_hash=hash_password("Password123!"),
        full_name="Trần Thị Shop (FashionHub)",
        phone="0902222222",
        role=UserRole.SHOP,
        fraud_score=0
    )

    # 4. Shipper
    shipper = User(
        email="shipper@fastship.vn",
        password_hash=hash_password("Password123!"),
        full_name="Lê Văn Shipper (FastShip)",
        phone="0987654321",
        role=UserRole.SHIPPER,
        fraud_score=0
    )

    # 5. Buyer
    buyer = User(
        email="buyer@customer.vn",
        password_hash=hash_password("Password123!"),
        full_name="Phạm Thị Khách Hàng (VIP Buyer)",
        phone="0912345678",
        role=UserRole.BUYER,
        fraud_score=0
    )

    # Additional merchant users for multi-region network
    shop3_user = User(email="shop3@homeliving.vn", password_hash=hash_password("Password123!"), full_name="Hoàng Văn Gia Dụng (HomeLiving)", phone="0903333333", role=UserRole.SHOP)
    shop4_user = User(email="shop4@beautycare.vn", password_hash=hash_password("Password123!"), full_name="Vũ Thị Mỹ Phẩm (BeautyCare)", phone="0904444444", role=UserRole.SHOP)
    shop5_user = User(email="shop5@bookworm.vn", password_hash=hash_password("Password123!"), full_name="Đặng Văn Tri Thức (BookWorm)", phone="0905555555", role=UserRole.SHOP)
    shop6_user = User(email="shop6@digitalzone.vn", password_hash=hash_password("Password123!"), full_name="Bùi Văn Công Nghệ (DigitalZone)", phone="0906666666", role=UserRole.SHOP)
    shop7_user = User(email="shop7@giftstationery.vn", password_hash=hash_password("Password123!"), full_name="Ngô Thị Quà Tặng (GiftShop)", phone="0907777777", role=UserRole.SHOP)
    shop8_user = User(email="shop8@tienichbd.vn", password_hash=hash_password("Password123!"), full_name="Lý Văn Tiện Ích (Tiện Ích 247)", phone="0908888888", role=UserRole.SHOP)

    db.add_all([admin, shop1_user, shop2_user, shipper, buyer, shop3_user, shop4_user, shop5_user, shop6_user, shop7_user, shop8_user])
    db.flush()

    print(">>> Seeding Multi-Region Shops (Hà Nội, Thái Nguyên, TP.HCM, Đà Nẵng, Cần Thơ, Hải Phòng)...")
    # Shop 1: In Hanoi (closest to buyer at 21.0360, 105.7950) -> distance ~ 0.59 km
    shop1 = Shop(
        owner_id=shop1_user.id,
        shop_name="TechStore Official Hà Nội",
        address="Số 123 Đường Cầu Giấy, Phường Quan Hoa, Quận Cầu Giấy, Hà Nội",
        latitude=21.0333,
        longitude=105.7997,
        commission_rate=0.05,
        wallet_balance=500000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 2: In HCMC (furthest) -> distance ~ 1130 km
    shop2 = Shop(
        owner_id=shop2_user.id,
        shop_name="FashionHub Lifestyle Sài Gòn",
        address="Số 88 Đường Nguyễn Huệ, Phường Bến Nghé, Quận 1, TP. Hồ Chí Minh",
        latitude=10.7769,
        longitude=106.7009,
        commission_rate=0.04,
        wallet_balance=1200000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 3: Thai Nguyen -> distance ~ 65 km
    shop3 = Shop(
        owner_id=shop3_user.id,
        shop_name="Gia Dụng Thông Minh Thái Nguyên",
        address="Số 45 Đường Hoàng Văn Thụ, TP. Thái Nguyên, Tỉnh Thái Nguyên",
        latitude=21.5928,
        longitude=105.8442,
        commission_rate=0.05,
        wallet_balance=750000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 4: Da Nang -> distance ~ 600 km
    shop4 = Shop(
        owner_id=shop4_user.id,
        shop_name="BeautyCare Center Đà Nẵng",
        address="Số 204 Đường Bạch Đằng, Quận Hải Châu, TP. Đà Nẵng",
        latitude=16.0544,
        longitude=108.2022,
        commission_rate=0.05,
        wallet_balance=620000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 5: Hanoi Hoan Kiem -> distance ~ 6.2 km
    shop5 = Shop(
        owner_id=shop5_user.id,
        shop_name="Tiệm Sách Tri Thức Hoàn Kiếm",
        address="Số 12 Phố Đinh Lễ, Phường Tràng Tiền, Quận Hoàn Kiếm, Hà Nội",
        latitude=21.0285,
        longitude=105.8542,
        commission_rate=0.03,
        wallet_balance=450000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 6: Can Tho -> distance ~ 1250 km
    shop6 = Shop(
        owner_id=shop6_user.id,
        shop_name="Digital Zone Cần Thơ",
        address="Số 30 Đường 30 Tháng 4, Quận Ninh Kiều, TP. Cần Thơ",
        latitude=10.0452,
        longitude=105.7469,
        commission_rate=0.05,
        wallet_balance=380000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 7: Hai Phong -> distance ~ 95 km
    shop7 = Shop(
        owner_id=shop7_user.id,
        shop_name="Văn Phòng Phẩm & Quà Tặng Hải Phòng",
        address="Số 72 Đường Lạch Tray, Quận Ngô Quyền, TP. Hải Phòng",
        latitude=20.8449,
        longitude=106.6881,
        commission_rate=0.04,
        wallet_balance=510000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 8: Binh Duong -> distance ~ 1110 km
    shop8 = Shop(
        owner_id=shop8_user.id,
        shop_name="Siêu Thị Tiện Ích Bình Dương",
        address="Số 150 Đại Lộ Bình Dương, TP. Thủ Dầu Một, Tỉnh Bình Dương",
        latitude=10.9805,
        longitude=106.6519,
        commission_rate=0.05,
        wallet_balance=890000.0,
        shop_secret=secrets.token_hex(32)
    )

    all_shops = [shop1, shop2, shop3, shop4, shop5, shop6, shop7, shop8]
    db.add_all(all_shops)
    db.flush()

    print(">>> Seeding catalog and essential products for the sample orders...")
    catalog_by_url = {entry["source_url"]: entry for entry in load_catalog()}
    p1, p2, p3, p4, p5 = [
        Product(**product_fields(catalog_by_url[url], shop.id))
        for url, shop in zip(ESSENTIAL_URLS, (shop1, shop1, shop1, shop2, shop2))
    ]
    db.add_all([p1, p2, p3, p4, p5])
    db.flush()
    catalog_models = [Product(**item) for item in generate_catalog_products(all_shops)]
    db.add_all(catalog_models)
    db.flush()

    print(">>> Creating Pre-Packaged Order #1 (PACKED, Ready for Shipper Handshake 1)...")
    order1 = Order(
        buyer_id=buyer.id,
        shop_id=shop1.id,
        total_amount=1890000.0,
        shipping_fee=25000.0,
        final_amount=1915000.0,
        status=OrderStatus.PACKED,
        shipping_address="Số 45 Ngõ 123 Đường Cầu Giấy, Phường Dịch Vọng, Quận Cầu Giấy, Hà Nội",
        buyer_latitude=21.0360,
        buyer_longitude=105.7950,
        masked_phone="091****678",
        payment_method=PaymentMethod.WALLET_ESCROW,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=2)
    )
    db.add(order1)
    db.flush()

    item1 = OrderItem(
        order_id=order1.id,
        product_id=p3.id,
        shop_id=shop1.id,
        quantity=1,
        unit_price=1890000.0
    )
    db.add(item1)

    # Package for Order 1 with HMAC Anti-Tamper QR
    token_str1, salt1, sig1, qr_b64_1 = generate_package_token(order1.id, shop1.id, shop1.shop_secret)
    pkg1 = Package(
        order_id=order1.id,
        shop_id=shop1.id,
        shipper_id=None,
        package_token_hash=sig1,
        salt=salt1,
        qr_code_data=token_str1,
        qr_image_base64=qr_b64_1,
        status=PackageStatus.CREATED,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=1)
    )
    db.add(pkg1)

    escrow1 = EscrowWallet(
        order_id=order1.id,
        buyer_id=buyer.id,
        shop_id=shop1.id,
        amount=order1.final_amount,
        commission_fee=round(order1.final_amount * shop1.commission_rate, 2),
        net_payout=round(order1.final_amount * (1 - shop1.commission_rate), 2),
        status=EscrowStatus.HELD
    )
    db.add(escrow1)

    # Order 1 status history
    h1_1 = OrderStatusHistory(
        order_id=order1.id,
        old_status=None,
        new_status=OrderStatus.PAID_ESCROW,
        changed_by_user_id=buyer.id,
        notes="Khách hàng đặt hàng thành công qua Ví Ký Quỹ Escrow.",
        created_at=order1.created_at
    )
    h1_2 = OrderStatusHistory(
        order_id=order1.id,
        old_status=OrderStatus.PAID_ESCROW,
        new_status=OrderStatus.PACKED,
        changed_by_user_id=shop1_user.id,
        notes="Shop đã đóng gói kiện hàng và dán tem QR niêm phong HMAC-SHA256.",
        created_at=order1.created_at + datetime.timedelta(minutes=30)
    )
    db.add_all([h1_1, h1_2])

    print(">>> Creating Pre-Packaged Order #2 (IN_TRANSIT, Ready for Buyer Handshake 2 Verification)...")
    order2 = Order(
        buyer_id=buyer.id,
        shop_id=shop1.id,
        total_amount=2250000.0,
        shipping_fee=20000.0,
        final_amount=2270000.0,
        status=OrderStatus.IN_TRANSIT,
        shipping_address="Số 45 Ngõ 123 Đường Cầu Giấy, Phường Dịch Vọng, Quận Cầu Giấy, Hà Nội",
        buyer_latitude=21.0360,
        buyer_longitude=105.7950,
        masked_phone="091****678",
        payment_method=PaymentMethod.VNPAY_ESCROW,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=5)
    )
    db.add(order2)
    db.flush()

    item2 = OrderItem(
        order_id=order2.id,
        product_id=p2.id,
        shop_id=shop1.id,
        quantity=1,
        unit_price=2250000.0
    )
    db.add(item2)

    token_str2, salt2, sig2, qr_b64_2 = generate_package_token(order2.id, shop1.id, shop1.shop_secret)
    pkg2 = Package(
        order_id=order2.id,
        shop_id=shop1.id,
        shipper_id=shipper.id,
        package_token_hash=sig2,
        salt=salt2,
        qr_code_data=token_str2,
        qr_image_base64=qr_b64_2,
        status=PackageStatus.PICKED_UP,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=4)
    )
    db.add(pkg2)

    escrow2 = EscrowWallet(
        order_id=order2.id,
        buyer_id=buyer.id,
        shop_id=shop1.id,
        amount=order2.final_amount,
        commission_fee=round(order2.final_amount * shop1.commission_rate, 2),
        net_payout=round(order2.final_amount * (1 - shop1.commission_rate), 2),
        status=EscrowStatus.HELD
    )
    db.add(escrow2)

    # Order 2 status history
    h2_1 = OrderStatusHistory(
        order_id=order2.id,
        old_status=None,
        new_status=OrderStatus.PAID_ESCROW,
        changed_by_user_id=buyer.id,
        notes="Đơn hàng được thanh toán ký quỹ qua VNPAY Escrow.",
        created_at=order2.created_at
    )
    h2_2 = OrderStatusHistory(
        order_id=order2.id,
        old_status=OrderStatus.PAID_ESCROW,
        new_status=OrderStatus.PACKED,
        changed_by_user_id=shop1_user.id,
        notes="TechStore đóng gói và dán tem QR niêm phong.",
        created_at=order2.created_at + datetime.timedelta(minutes=20)
    )
    h2_3 = OrderStatusHistory(
        order_id=order2.id,
        old_status=OrderStatus.PACKED,
        new_status=OrderStatus.IN_TRANSIT,
        changed_by_user_id=shipper.id,
        notes=f"Tài xế {shipper.full_name} đã quét mã nhận hàng tại kho TechStore (Handshake 1).",
        created_at=order2.created_at + datetime.timedelta(hours=1)
    )
    db.add_all([h2_1, h2_2, h2_3])

    # Initial Shop Wallet Transactions
    for s in all_shops:
        tx = WalletTransaction(
            shop_id=s.id,
            order_id=None,
            amount=s.wallet_balance,
            transaction_type="INITIAL_BALANCE",
            balance_after=s.wallet_balance,
            description="Số dư ban đầu của gian hàng",
            created_at=datetime.datetime.utcnow() - datetime.timedelta(days=1)
        )
        db.add(tx)

    # Initial Audit Logs
    audit1 = AuditLog(
        event_type="TOKEN_GENERATED",
        order_id=order1.id,
        package_id=pkg1.id,
        user_id=shop1_user.id,
        details="Generated anti-tamper QR packaging token for Order #1"
    )
    audit2 = AuditLog(
        event_type="HANDSHAKE_PICKUP",
        order_id=order2.id,
        package_id=pkg2.id,
        user_id=shipper.id,
        details=f"Shipper {shipper.full_name} picked up Package for Order #2 from TechStore warehouse"
    )
    db.add_all([audit1, audit2])

    db.flush()

    seed_product_categories(db)
    return len(catalog_models) + 5

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    seed()
