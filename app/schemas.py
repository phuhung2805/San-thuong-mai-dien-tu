import datetime
import re
from typing import List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

# ----------------- Auth & User Schemas -----------------
class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: str
    phone: Optional[str] = None
    role: str = "Buyer"  # Admin, Shop, Shipper, Buyer

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    role: str
    email: str
    full_name: str

class OtpRequired(BaseModel):
    otp_required: Literal[True] = True
    otp_token: str

class OtpCode(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")

class OtpLogin(OtpCode):
    otp_token: str

class OtpDisable(OtpCode):
    password: str

class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    phone: Optional[str] = None
    role: str
    fraud_score: int
    totp_enabled: bool = False
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=6)

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    reset_token: str
    new_password: str = Field(..., min_length=6)

# ----------------- Shop Schemas -----------------
class ShopCreate(BaseModel):
    shop_name: str
    address: str
    latitude: Optional[float] = 21.0285
    longitude: Optional[float] = 105.8542
    commission_rate: Optional[float] = 0.05

class ShopResponse(BaseModel):
    id: int
    owner_id: int
    shop_name: str
    address: str
    latitude: float
    longitude: float
    commission_rate: float
    description: Optional[str] = None
    phone: Optional[str] = None
    logo: Optional[str] = None
    status: str
    reject_reason: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- Product Schemas -----------------
class VariantInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    price: float = Field(gt=0, allow_inf_nan=False)
    stock: int = Field(ge=0, le=2_147_483_647)
    sku: str = Field(min_length=1, max_length=80)

class VariantResponse(VariantInput):
    id: int

    class Config:
        from_attributes = True

class VariantEdit(VariantInput):
    expected_stock: Optional[int] = Field(default=None, ge=0)

class ProductCreate(BaseModel):
    name: str
    description: Optional[str] = None
    price: float = Field(..., gt=0, allow_inf_nan=False)
    stock_quantity: int = Field(..., ge=0, le=2_147_483_647)
    category: str
    category_id: Optional[int] = None
    images: Optional[str] = None # JSON array string or comma separated URLs
    original_price: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    is_visible: bool = True

class ProductResponse(BaseModel):
    id: int
    shop_id: int
    name: str
    description: Optional[str] = None
    price: float
    original_price: Optional[float] = None
    discount_percent: int = 0
    stock_quantity: int
    sold_count: int = 0
    category: str
    category_id: Optional[int] = None
    variants: List[VariantResponse] = []
    images: Optional[str] = None
    images_list: List[str] = []
    shop_name: Optional[str] = None
    shop_location: Optional[str] = None
    distance_km: Optional[float] = None
    avg_rating: float = 0.0
    review_count: int = 0
    low_stock_warning: bool = False
    is_visible: bool = True

    class Config:
        from_attributes = True

# ----------------- Cart & Checkout Schemas -----------------
class CartItemInput(BaseModel):
    product_id: int
    variant_id: Optional[int] = None
    quantity: int = Field(..., gt=0)

class VoucherSelection(BaseModel):
    items: List[CartItemInput]
    platform_voucher: Optional[str] = Field(default=None, max_length=40)
    shop_vouchers: dict[int, str] = Field(default_factory=dict)

VN_PHONE = r"^(0|\+84)(3|5|7|8|9)\d{8}$"


class CheckoutRequest(VoucherSelection):
    shipping_address: str = Field(..., min_length=10, max_length=255)
    phone: str = Field(..., max_length=20)

    @field_validator("shipping_address")
    @classmethod
    def address_not_blank(cls, value):
        value = " ".join(value.split())
        if len(value) < 10:
            raise ValueError("Vui lòng nhập địa chỉ nhận hàng đầy đủ (số nhà, đường, phường/xã, tỉnh/thành).")
        return value

    @field_validator("phone")
    @classmethod
    def vietnamese_phone(cls, value):
        digits = re.sub(r"[\s.\-]", "", value)
        if not re.fullmatch(VN_PHONE, digits):
            raise ValueError("Số điện thoại không hợp lệ (10 số, bắt đầu bằng 0).")
        return digits
    buyer_latitude: Optional[float] = 21.0300
    buyer_longitude: Optional[float] = 105.8500
    payment_method: Literal["COD", "WALLET_ESCROW", "VNPAY_ESCROW", "MOMO_ESCROW"] = "WALLET_ESCROW"

class ShippingQuoteRequest(BaseModel):
    product_ids: List[int]
    buyer_latitude: Optional[float] = 21.0300
    buyer_longitude: Optional[float] = 105.8500

class OrderItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    quantity: int
    unit_price: float
    status: str

    class Config:
        from_attributes = True

class PackageResponse(BaseModel):
    id: int
    order_id: int
    shop_id: int
    shipper_id: Optional[int] = None
    status: str
    failed_reason: Optional[str] = None
    qr_code_data: str
    qr_image_base64: Optional[str] = None
    created_at: datetime.datetime
    verified_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

class OrderStatusHistoryResponse(BaseModel):
    id: int
    order_id: int
    old_status: Optional[str] = None
    new_status: str
    notes: Optional[str] = None
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class OrderResponse(BaseModel):
    id: int
    buyer_id: int
    shop_id: Optional[int] = None
    shop_name: Optional[str] = None
    total_amount: float
    shipping_fee: float
    final_amount: float
    status: str
    shipping_address: str
    masked_phone: Optional[str] = None
    payment_method: str
    created_at: datetime.datetime
    items: List[OrderItemResponse] = []
    packages: List[PackageResponse] = []
    status_history: List[OrderStatusHistoryResponse] = []

    class Config:
        from_attributes = True

# ----------------- Verification & Handshake Schemas -----------------
class QRVerificationRequest(BaseModel):
    qr_token: str
    notes: Optional[str] = None

class DeliveryFailedRequest(BaseModel):
    package_id: int
    reason: str
    notes: Optional[str] = None

class HandshakeResult(BaseModel):
    success: bool
    message: str
    package_id: int
    order_id: int
    status: str
    timestamp: datetime.datetime

# ----------------- Escrow & Wallet Schemas -----------------
class EscrowResponse(BaseModel):
    id: int
    order_id: int
    buyer_id: int
    shop_id: int
    amount: float
    commission_fee: float
    net_payout: float
    status: str
    updated_at: datetime.datetime

    class Config:
        from_attributes = True

class WalletTransactionResponse(BaseModel):
    id: int
    shop_id: int
    order_id: Optional[int] = None
    amount: float
    transaction_type: str
    balance_after: float
    description: Optional[str] = None
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class CancelOrderRequest(BaseModel):
    reason: Optional[str] = "Khách hàng yêu cầu hủy đơn"

# ----------------- Dispute Schemas -----------------
class DisputeCreate(BaseModel):
    order_id: int
    package_id: Optional[int] = None
    reason: str
    notes: Optional[str] = None
    proof_image: Optional[str] = None

class DisputeResolveRequest(BaseModel):
    status: Optional[str] = None  # Ignored: the action decides the resulting status. Kept for old clients.
    action: str  # REFUND_BUYER, RELEASE_TO_SHOP, FLAG_FRAUD, REJECT_DISPUTE
    admin_notes: Optional[str] = None

class DisputeResponse(BaseModel):
    id: int
    order_id: int
    package_id: Optional[int] = None
    reporter_id: int
    reporter_name: Optional[str] = None
    reason: str
    status: str
    proof_image: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime.datetime
    resolved_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

# ----------------- Review Schemas -----------------
class ReviewCreate(BaseModel):
    product_id: int
    order_id: int
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=3000)
    media_urls: Optional[str] = Field(default=None, max_length=6000)
    photo_urls: Optional[List[str]] = Field(default=None, max_length=3)

class ReviewResponse(BaseModel):
    id: int
    product_id: int
    buyer_id: int
    buyer_name: Optional[str] = None
    order_id: int
    rating: int
    comment: Optional[str] = None
    media_urls: Optional[str] = None
    photo_urls: List[str] = []
    moderation_status: str = "PUBLIC"
    is_verified_purchase: bool
    created_at: datetime.datetime

    class Config:
        from_attributes = True

# ----------------- Product Detail Schemas -----------------
class ShopDetail(BaseModel):
    id: int
    shop_name: str
    address: str
    latitude: float
    longitude: float
    commission_rate: float

    class Config:
        from_attributes = True

class ProductDetailResponse(BaseModel):
    id: int
    shop_id: int
    name: str
    description: Optional[str] = None
    price: float
    original_price: Optional[float] = None
    discount_percent: int = 0
    stock_quantity: int
    sold_count: int = 0
    category: str
    category_id: Optional[int] = None
    subcategory: Optional[str] = None
    variants: List[VariantResponse] = []
    images: Optional[str] = None
    images_list: List[str] = []
    shop_info: Optional[ShopDetail] = None
    shop_location: Optional[str] = None
    distance_km: Optional[float] = None
    average_rating: float = 0.0
    review_count: int = 0
    low_stock_warning: bool = False
    reviews: List[ReviewResponse] = []

    class Config:
        from_attributes = True

# ----------------- Admin Analytics -----------------
class AuditLogResponse(BaseModel):
    id: int
    event_type: str
    order_id: Optional[int] = None
    package_id: Optional[int] = None
    user_id: Optional[int] = None
    details: Optional[str] = None
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class AdminDashboardStats(BaseModel):
    total_gmv: float
    total_commission: float
    net_seller_payout: float
    total_escrow_holding: float = 0.0
    active_sellers: int
    active_shippers: int
    total_orders: int
    total_packages: int
    safe_delivery_rate: float
    dispute_count: int
    open_dispute_count: int = 0
    flagged_fraud_count: int
    status_distribution: dict = {}
