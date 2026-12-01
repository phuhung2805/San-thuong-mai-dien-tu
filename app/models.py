import datetime
from sqlalchemy import event, true
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.database import Base

class UserRole:
    ADMIN = "Admin"
    SHOP = "Shop"
    SHIPPER = "Shipper"
    BUYER = "Buyer"
    ALL = [ADMIN, SHOP, SHIPPER, BUYER]

class ShopStatus:
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    REJECTED = "REJECTED"


class OrderStatus:
    PENDING = "PENDING"
    PAID_ESCROW = "PAID_ESCROW"
    PACKED = "PACKED"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED_VERIFIED = "DELIVERED_VERIFIED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    DISPUTED = "DISPUTED"
    DELIVERY_FAILED = "DELIVERY_FAILED"

class PackageStatus:
    CREATED = "CREATED"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    TAMPERED = "TAMPERED"
    DELIVERY_FAILED = "DELIVERY_FAILED"
    CANCELLED = "CANCELLED"

class EscrowStatus:
    AWAITING_COD = "AWAITING_COD"  # COD order: no money yet, the shipper collects cash on delivery
    HELD = "HELD"
    RELEASED = "RELEASED"
    REFUNDED = "REFUNDED"
    DISPUTED = "DISPUTED"

class DisputeStatus:
    OPEN = "OPEN"
    INVESTIGATING = "INVESTIGATING"
    RESOLVED = "RESOLVED"
    FRAUD_FLAGGED = "FRAUD_FLAGGED"
    REJECTED = "REJECTED"

class PaymentMethod:
    COD = "COD"
    WALLET_ESCROW = "WALLET_ESCROW"
    VNPAY_ESCROW = "VNPAY_ESCROW"
    MOMO_ESCROW = "MOMO_ESCROW"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    phone = Column(String(50), nullable=True)
    role = Column(String(50), nullable=False, default=UserRole.BUYER)
    fraud_score = Column(Integer, default=0)  # Fraud warning score (Module 8)
    token_version = Column(Integer, nullable=False, default=0)  # Bumped on password change: old JWTs stop working
    totp_secret = Column(String(64))
    totp_pending_secret = Column(String(64))
    reset_token = Column(String(255), nullable=True) # Password reset token (Module 1)
    reset_token_expiry = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    shops = relationship("Shop", back_populates="owner", cascade="all, delete-orphan")
    buyer_orders = relationship("Order", back_populates="buyer", foreign_keys="[Order.buyer_id]")
    shipper_packages = relationship("Package", back_populates="shipper", foreign_keys="[Package.shipper_id]")
    disputes = relationship("Dispute", back_populates="reporter")
    reviews = relationship("Review", back_populates="buyer")

    @property
    def totp_enabled(self):
        return bool(self.totp_secret)


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    attempts = Column(Integer, nullable=False, default=0)
    consumed = Column(Boolean, nullable=False, default=False)


class Shop(Base):
    __tablename__ = "shops"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    shop_name = Column(String(255), nullable=False)
    address = Column(String(255), nullable=False)
    latitude = Column(Float, default=21.0285)   # Default Hanoi coords
    longitude = Column(Float, default=105.8542)
    commission_rate = Column(Float, default=0.05)  # 5% default
    wallet_balance = Column(Float, default=0.0)
    shop_secret = Column(String(128), nullable=False)  # Secret key for HMAC tokenization
    description = Column(Text)
    phone = Column(String(50))
    logo = Column(String(2048))
    status = Column(String(16), nullable=False, default=ShopStatus.ACTIVE, server_default=ShopStatus.ACTIVE)
    reject_reason = Column(Text)

    # Relationships
    owner = relationship("User", back_populates="shops")
    products = relationship("Product", back_populates="shop", cascade="all, delete-orphan")
    packages = relationship("Package", back_populates="shop")
    order_items = relationship("OrderItem", back_populates="shop")
    escrow_wallets = relationship("EscrowWallet", back_populates="shop")
    wallet_transactions = relationship("WalletTransaction", back_populates="shop", cascade="all, delete-orphan")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("parent_id", "name"),)

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    parent_id = Column(Integer, ForeignKey("categories.id"), index=True)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False)
    original_price = Column(Float, nullable=True)  # Struck-through list price; None means no discount
    stock_quantity = Column(Integer, nullable=False, default=0)
    sold_count = Column(Integer, default=0) # Number of items sold
    category = Column(String(100), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("categories.id"), index=True)
    images = Column(Text, nullable=True)  # Comma-separated or JSON list of URLs
    rating = Column(Float, default=4.8)  # Base product rating (3.5 - 5.0)
    is_visible = Column(Boolean, nullable=False, default=True, server_default=true())

    # Relationships
    shop = relationship("Shop", back_populates="products")
    order_items = relationship("OrderItem", back_populates="product")
    reviews = relationship("Review", back_populates="product")
    variants = relationship("ProductVariant", cascade="all, delete-orphan", order_by="ProductVariant.id")


class ProductVariant(Base):
    __tablename__ = "product_variants"
    __table_args__ = (UniqueConstraint("product_id", "sku"),)

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    price = Column(Float, nullable=False)
    stock = Column(Integer, nullable=False)
    sku = Column(String(80), nullable=False)


class StockChange(Base):
    __tablename__ = "stock_changes"

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    variant_id = Column(Integer, ForeignKey("product_variants.id"))
    delta = Column(Integer, nullable=False)
    reason = Column(Text)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.datetime.utcnow)


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=True)  # Sub-order per shop
    total_amount = Column(Float, nullable=False)
    shop_discount = Column(Float, nullable=False, default=0)
    platform_discount = Column(Float, nullable=False, default=0)
    shipping_fee = Column(Float, default=0.0)
    final_amount = Column(Float, nullable=False)
    status = Column(String(50), default=OrderStatus.PENDING, index=True)
    confirmed_at = Column(DateTime)
    shipping_address = Column(String(255), nullable=False)
    buyer_latitude = Column(Float, default=21.0300)
    buyer_longitude = Column(Float, default=105.8500)
    masked_phone = Column(String(50), nullable=True)
    payment_method = Column(String(50), default=PaymentMethod.WALLET_ESCROW)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    buyer = relationship("User", back_populates="buyer_orders", foreign_keys=[buyer_id])
    shop = relationship("Shop", foreign_keys=[shop_id])
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    packages = relationship("Package", back_populates="order", cascade="all, delete-orphan")
    escrow = relationship("EscrowWallet", back_populates="order", uselist=False, cascade="all, delete-orphan")
    disputes = relationship("Dispute", back_populates="order")
    reviews = relationship("Review", back_populates="order")
    status_history = relationship("OrderStatusHistory", back_populates="order", cascade="all, delete-orphan", order_by="OrderStatusHistory.created_at")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    variant_id = Column(Integer, ForeignKey("product_variants.id"))
    variant_name = Column(String(120))
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Float, nullable=False)
    status = Column(String(50), default="ACTIVE")

    # Relationships
    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")
    shop = relationship("Shop", back_populates="order_items")


class Package(Base):
    __tablename__ = "packages"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False)
    shipper_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Cryptographic anti-tamper fields
    package_token_hash = Column(String(255), nullable=False, index=True)
    salt = Column(String(64), nullable=False)
    qr_code_data = Column(Text, nullable=False)  # Raw QR payload / token string
    qr_image_base64 = Column(Text, nullable=True) # Data URI of generated QR image

    status = Column(String(50), default=PackageStatus.CREATED, index=True)
    failed_reason = Column(String(255), nullable=True) # Reason if delivery failed (Module 3)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    verified_at = Column(DateTime, nullable=True)

    # Relationships
    order = relationship("Order", back_populates="packages")
    shop = relationship("Shop", back_populates="packages")
    shipper = relationship("User", back_populates="shipper_packages", foreign_keys=[shipper_id])
    disputes = relationship("Dispute", back_populates="package")


class OrderStatusHistory(Base):
    """
    Module 5: Audit log tracking the state machine lifecycle transitions of orders.
    """
    __tablename__ = "order_status_history"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    old_status = Column(String(50), nullable=True)
    new_status = Column(String(50), nullable=False)
    changed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    order = relationship("Order", back_populates="status_history")
    changed_by = relationship("User")


class WalletTransaction(Base):
    """
    Module 6: Ledger recording all shop wallet balance movements (credits, debits, commissions).
    """
    __tablename__ = "wallet_transactions"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    amount = Column(Float, nullable=False)
    transaction_type = Column(String(50), nullable=False)  # PAYOUT_RELEASE, COMMISSION_FEE, REFUND, WITHDRAW
    balance_after = Column(Float, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    shop = relationship("Shop", back_populates="wallet_transactions")
    order = relationship("Order")


class EscrowWallet(Base):
    __tablename__ = "escrow_wallets"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, unique=True)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False)
    amount = Column(Float, nullable=False)
    commission_fee = Column(Float, default=0.0)
    net_payout = Column(Float, default=0.0)
    status = Column(String(50), default=EscrowStatus.HELD, index=True)
    release_at = Column(DateTime, nullable=True)  # End of the buyer's inspection window; paid out automatically after it
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    order = relationship("Order", back_populates="escrow")
    shop = relationship("Shop", back_populates="escrow_wallets")


class Dispute(Base):
    __tablename__ = "disputes"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    package_id = Column(Integer, ForeignKey("packages.id"), nullable=True)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(String(255), nullable=False)
    status = Column(String(50), default=DisputeStatus.OPEN, index=True)
    proof_image = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    # Relationships
    order = relationship("Order", back_populates="disputes")
    package = relationship("Package", back_populates="disputes")
    reporter = relationship("User", back_populates="disputes")


class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    rating = Column(Integer, nullable=False)  # 1 to 5
    comment = Column(Text, nullable=True)
    media_urls = Column(Text, nullable=True)
    moderation_status = Column(String(16), nullable=False, default="PUBLIC")
    is_verified_purchase = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    product = relationship("Product", back_populates="reviews")
    buyer = relationship("User", back_populates="reviews")
    order = relationship("Order", back_populates="reviews")


class ProductQuestion(Base):
    __tablename__ = "product_questions"

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question = Column(Text, nullable=False)
    answer = Column(Text)
    moderation_status = Column(String(16), nullable=False, default="PUBLIC")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    product = relationship("Product")


class ContentReport(Base):
    __tablename__ = "content_reports"
    __table_args__ = (UniqueConstraint("target_type", "target_id", "reporter_id"),)

    id = Column(Integer, primary_key=True)
    target_type = Column(String(16), nullable=False)
    target_id = Column(Integer, nullable=False)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(Text, nullable=False)
    resolved = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class Voucher(Base):
    __tablename__ = "vouchers"

    id = Column(Integer, primary_key=True)
    code = Column(String(40), unique=True, nullable=False)
    scope = Column(String(16), nullable=False)
    shop_id = Column(Integer, ForeignKey("shops.id"), index=True)
    type = Column(String(16), nullable=False)
    value = Column(Integer, nullable=False)
    max_discount = Column(Integer)
    min_order_value = Column(Integer, nullable=False, default=0)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    usage_limit = Column(Integer)
    per_user_limit = Column(Integer, nullable=False, default=1)
    used_count = Column(Integer, nullable=False, default=0)
    active = Column(Boolean, nullable=False, default=True)


class VoucherUsage(Base):
    __tablename__ = "voucher_usages"

    id = Column(Integer, primary_key=True)
    voucher_id = Column(Integer, ForeignKey("vouchers.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)


class VoucherUsageOrder(Base):
    __tablename__ = "voucher_usage_orders"

    usage_id = Column(Integer, ForeignKey("voucher_usages.id"), primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), primary_key=True, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(100), nullable=False, index=True)  # TOKEN_GENERATED, HANDSHAKE_PICKUP, HANDSHAKE_DELIVERY, ESCROW_LOCKED, ESCROW_RELEASED, DISPUTE_FILED, FRAUD_FLAGGED, DELIVERY_FAILED, ORDER_CANCELLED
    order_id = Column(Integer, nullable=True)
    package_id = Column(Integer, nullable=True)
    user_id = Column(Integer, nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


def _reject_audit_change(mapper, connection, target):
    raise ValueError("Audit log entries are append-only")


event.listen(AuditLog, "before_update", _reject_audit_change)
event.listen(AuditLog, "before_delete", _reject_audit_change)
