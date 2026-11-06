import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from app.config import settings
from app.database import engine, Base, ensure_product_columns
import app.models  # Ensure all models are registered

# Create database tables
Base.metadata.create_all(bind=engine)
ensure_product_columns(engine)

# Import module routers
from app.modules.auth.router import router as auth_router
from app.modules.shop.router import router as shop_router
from app.modules.shipper.router import router as shipper_router
from app.modules.buyer.router import router as buyer_router
from app.modules.order.router import router as order_router
from app.modules.escrow.router import router as escrow_router
from app.modules.discovery.router import router as discovery_router
from app.modules.dispute.router import router as dispute_router
from app.modules.review.router import router as review_router
from app.modules.admin.router import router as admin_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.PROJECT_VERSION,
    description="""
    ## Secure Multi-Vendor E-Commerce Platform with End-to-End Anti-Tamper Packaging & Escrow Verification
    
    ### Key Security Innovations:
    1. **Dynamic Anti-Tamper QR Tokenization**: Cryptographically sealed using HMAC-SHA256 (order_id + shop_secret + timestamp + salt).
    2. **4-Party RBAC Handshake**: Admin, Shop, Shipper, Buyer validation.
    3. **Automated Escrow Fund Release**: Money is held in EscrowWallets and released ONLY upon valid buyer camera QR verification.
    4. **Supply Chain Fraud Defense**: Immediate dispute freeze, fraud score penalty, and privacy-masked shipping waybills.
    """
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static folder
static_dir = os.path.join(os.path.dirname(__file__), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Register all 10 sub-module routers
app.include_router(auth_router)
app.include_router(shop_router)
app.include_router(shipper_router)
app.include_router(buyer_router)
app.include_router(order_router)
app.include_router(escrow_router)
app.include_router(discovery_router)
app.include_router(dispute_router)
app.include_router(review_router)
app.include_router(admin_router)

from typing import Optional
from fastapi import Depends, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas import ProductDetailResponse
from app.modules.discovery.router import get_product_detail

@app.get("/api/products/{product_id}", response_model=ProductDetailResponse, tags=["Module 7: Discovery & Privacy Masking"])
def get_product_detail_root(
    product_id: int,
    buyer_lat: Optional[float] = Query(None, description="Buyer latitude for geo-sorting"),
    buyer_lon: Optional[float] = Query(None, description="Buyer longitude for geo-sorting"),
    db: Session = Depends(get_db)
):
    return get_product_detail(product_id, buyer_lat, buyer_lon, db)

@app.get("/product/{product_id}", response_class=HTMLResponse)
async def serve_product_detail_page(product_id: int):
    detail_file = os.path.join(os.path.dirname(__file__), "templates", "product_detail.html")
    if os.path.exists(detail_file):
        return FileResponse(detail_file)
    return HTMLResponse("<h1>Trang chi tiết sản phẩm</h1>")

from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from app.security import decode_access_token

def get_user_from_request(request: Request) -> Optional[dict]:
    cookie_val = request.cookies.get("access_token")
    if not cookie_val:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            cookie_val = auth_header[7:]
    if not cookie_val:
        return None
    if cookie_val.startswith("Bearer "):
        cookie_val = cookie_val[7:]
    return decode_access_token(cookie_val)

@app.get("/auth/login", response_class=HTMLResponse)
async def serve_auth_login():
    login_file = os.path.join(os.path.dirname(__file__), "templates", "auth_login.html")
    if os.path.exists(login_file):
        return FileResponse(login_file)
    return HTMLResponse("<h1>Đăng Nhập Khách Hàng</h1>")

@app.get("/auth/register", response_class=HTMLResponse)
async def serve_auth_register():
    reg_file = os.path.join(os.path.dirname(__file__), "templates", "auth_register.html")
    if os.path.exists(reg_file):
        return FileResponse(reg_file)
    return HTMLResponse("<h1>Đăng Ký Tài Khoản</h1>")

@app.get("/shop/login", response_class=HTMLResponse)
async def serve_shop_login():
    shop_login_file = os.path.join(os.path.dirname(__file__), "templates", "shop_login.html")
    if os.path.exists(shop_login_file):
        return FileResponse(shop_login_file)
    return HTMLResponse("<h1>Đăng Nhập Gian Hàng</h1>")

@app.get("/shop", response_class=HTMLResponse)
async def serve_shop_dashboard(request: Request):
    shop_file = os.path.join(os.path.dirname(__file__), "templates", "shop_dashboard.html")
    if os.path.exists(shop_file):
        return FileResponse(shop_file)
    return HTMLResponse("<h1>Kênh Người Bán (Shop Portal)</h1>")

@app.get("/shipper/login", response_class=HTMLResponse)
async def serve_shipper_login():
    shipper_login_file = os.path.join(os.path.dirname(__file__), "templates", "shipper_login.html")
    if os.path.exists(shipper_login_file):
        return FileResponse(shipper_login_file)
    return HTMLResponse("<h1>Đăng Nhập Tài Xế FastShip</h1>")

@app.get("/shipper-sw.js", include_in_schema=False)
async def serve_shipper_service_worker():
    # Served from the root because a worker under /static could not control /shipper.
    return FileResponse(
        os.path.join(static_dir, "shipper-sw.js"),
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/shipper"}
    )

@app.get("/shipper", response_class=HTMLResponse)
async def serve_shipper_dashboard(request: Request):
    shipper_file = os.path.join(os.path.dirname(__file__), "templates", "shipper_dashboard.html")
    if os.path.exists(shipper_file):
        return FileResponse(shipper_file)
    return HTMLResponse("<h1>Cổng Điều Phối FastShip</h1>")

@app.get("/admin/login", response_class=HTMLResponse)
async def serve_admin_login():
    admin_login_file = os.path.join(os.path.dirname(__file__), "templates", "admin_login.html")
    if os.path.exists(admin_login_file):
        return FileResponse(admin_login_file)
    return HTMLResponse("<h1>Đăng Nhập Quản Trị Sàn</h1>")

@app.get("/admin", response_class=HTMLResponse)
async def serve_admin_dashboard(request: Request):
    admin_file = os.path.join(os.path.dirname(__file__), "templates", "admin_dashboard.html")
    if os.path.exists(admin_file):
        return FileResponse(admin_file)
    return HTMLResponse("<h1>Trung Tâm Radar Giám Sát Sàn (Admin)</h1>")

@app.get("/orders", response_class=HTMLResponse)
@app.get("/profile", response_class=HTMLResponse)
@app.get("/cart/checkout", response_class=HTMLResponse)
async def serve_protected_customer_routes(request: Request):
    payload = get_user_from_request(request)
    if not payload:
        return RedirectResponse(url=f"/auth/login?redirect={request.url.path}", status_code=303)
    index_file = os.path.join(os.path.dirname(__file__), "templates", "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return HTMLResponse("<h1>Trang Khách Hàng</h1>")

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = os.path.join(os.path.dirname(__file__), "templates", "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return HTMLResponse("<h1>Secure E-Commerce Platform API is running! Check /docs for Swagger UI.</h1>")

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "platform": settings.PROJECT_NAME,
        "version": settings.PROJECT_VERSION
    }
