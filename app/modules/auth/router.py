import time
import logging
import secrets
import datetime
import base64
import io
import pyotp
import qrcode
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import User, Shop, ShopStatus, UserRole, AuditLog, OtpChallenge
from app.schemas import (
    UserRegister, UserLogin, TokenResponse, UserResponse,
    ChangePasswordRequest, ForgotPasswordRequest, ResetPasswordRequest,
    OtpRequired, OtpCode, OtpLogin, OtpDisable,
)
from app.security import hash_password, verify_password, create_access_token, decode_access_token
from app.modules.auth.dependencies import get_current_user, require_role

router = APIRouter(prefix="/api/auth", tags=["Module 1: Identity & RBAC"])

logger = logging.getLogger(__name__)

# Same reply whether or not the email exists, and never containing the token.
FORGOT_PASSWORD_RESPONSE = {
    "success": True,
    "message": "Nếu email tồn tại trong hệ thống, mã khôi phục mật khẩu đã được gửi."
}

# In-memory Rate Limiting tracker: email/IP -> list of failed attempt timestamps
FAILED_LOGIN_ATTEMPTS = defaultdict(list)
MAX_FAILED_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 60  # 1 minute window

def check_login_rate_limit(key: str, credential: str = "mật khẩu"):
    now = time.time()
    # Filter attempts within the sliding window
    FAILED_LOGIN_ATTEMPTS[key] = [t for t in FAILED_LOGIN_ATTEMPTS[key] if now - t < RATE_LIMIT_WINDOW_SECONDS]
    if len(FAILED_LOGIN_ATTEMPTS[key]) >= MAX_FAILED_ATTEMPTS:
        remaining_seconds = int(RATE_LIMIT_WINDOW_SECONDS - (now - FAILED_LOGIN_ATTEMPTS[key][0]))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"CẢNH BÁO BẢO MẬT: Đã nhập sai {credential} 5 lần. Vui lòng thử lại sau {max(1, remaining_seconds)} giây."
        )

def record_failed_attempt(key: str):
    FAILED_LOGIN_ATTEMPTS[key].append(time.time())

def clear_failed_attempts(key: str):
    FAILED_LOGIN_ATTEMPTS.pop(key, None)


def secure_cookie(request: Request) -> bool:
    return settings.IS_PRODUCTION or request.url.scheme == "https"


def issue_session(user: User, request: Request, response: Response) -> str:
    """A JWT bound to the user's current token_version, also set as a cookie for page navigation."""
    token = create_access_token({
        "sub": str(user.id), "role": user.role, "email": user.email, "tv": user.token_version or 0
    })
    response.set_cookie(
        key="access_token", value=token, secure=secure_cookie(request),
        httponly=False, max_age=86400, samesite="lax",
    )
    return token


def revoke_sessions(user: User):
    """Every token issued before this call stops working."""
    user.token_version = (user.token_version or 0) + 1


@router.post("/register", response_model=TokenResponse)
def register_user(req: UserRegister, request: Request, response: Response, db: Session = Depends(get_db)):
    # Check existing email
    existing_user = db.query(User).filter(User.email == req.email.lower()).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email is already registered")
    
    if req.role not in UserRole.ALL:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {', '.join(UserRole.ALL)}")

    # Admin accounts are provisioned out of band, never through public signup.
    if req.role == UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Không thể tự đăng ký tài khoản quản trị viên")
    
    new_user = User(
        email=req.email.lower(),
        password_hash=hash_password(req.password),
        full_name=req.full_name,
        phone=req.phone,
        role=req.role
    )
    db.add(new_user)
    db.flush()
    
    # If registering as a Shop, create an initial Shop entity with a unique HMAC secret
    if req.role == UserRole.SHOP:
        shop = Shop(
            owner_id=new_user.id,
            shop_name=f"Shop của {new_user.full_name}",
            address="Hà Nội, Việt Nam",
            latitude=21.0285,
            longitude=105.8542,
            commission_rate=0.05,
            wallet_balance=0.0,
            status=ShopStatus.PENDING,
            phone=req.phone,
            shop_secret=secrets.token_hex(32)
        )
        db.add(shop)
    db.commit()

    token = issue_session(new_user, request, response)
    return TokenResponse(
        access_token=token,
        user_id=new_user.id,
        role=new_user.role,
        email=new_user.email,
        full_name=new_user.full_name
    )

@router.post("/login", response_model=TokenResponse | OtpRequired)
def login_user(req: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    rate_limit_key = f"{client_ip}:{req.email.lower()}"

    # Enforce Anti-Brute Force Rate Limiting
    check_login_rate_limit(rate_limit_key)

    user = db.query(User).filter(User.email == req.email.lower()).first()
    if not user or not verify_password(req.password, user.password_hash):
        record_failed_attempt(rate_limit_key)
        attempts_left = MAX_FAILED_ATTEMPTS - len(FAILED_LOGIN_ATTEMPTS[rate_limit_key])
        if attempts_left > 0:
            raise HTTPException(
                status_code=401,
                detail=f"Email hoặc mật khẩu không chính xác. Bạn còn {attempts_left} lần thử trước khi bị khóa tạm thời."
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Đã vượt quá số lần thử đăng nhập cho phép. Vui lòng thử lại sau 1 phút."
            )

    # Login successful -> reset failed counter
    clear_failed_attempts(rate_limit_key)

    if user.totp_enabled:
        now = datetime.datetime.utcnow()
        lifetime = datetime.timedelta(minutes=5)
        nonce = secrets.token_hex(24)
        payload = {"purpose": "login_otp", "jti": nonce, "sub": str(user.id), "tv": user.token_version}
        db.query(OtpChallenge).filter(OtpChallenge.expires_at <= now).delete()
        db.add(OtpChallenge(id=nonce, user_id=user.id, expires_at=now + lifetime))
        db.commit()
        return OtpRequired(otp_token=create_access_token(payload, lifetime))
    return session_response(user, request, response)


def session_response(user, request, response):
    return TokenResponse(
        access_token=issue_session(user, request, response),
        user_id=user.id,
        role=user.role,
        email=user.email,
        full_name=user.full_name
    )


@router.post("/login/otp", response_model=TokenResponse)
def login_otp(req: OtpLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    payload = decode_access_token(req.otp_token, purpose="login_otp")
    if not payload:
        raise HTTPException(401, "Phiên xác thực đã hết hạn. Vui lòng đăng nhập lại.")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.totp_enabled or user.token_version != payload["tv"]:
        raise HTTPException(401, "Phiên xác thực đã hết hiệu lực.")
    key = f"otp:{request.client.host if request.client else 'unknown'}:{user.id}"
    check_login_rate_limit(key, "mã xác thực")
    valid = pyotp.TOTP(user.totp_secret).verify(req.code, valid_window=1)
    challenge = db.query(OtpChallenge).filter(
        OtpChallenge.id == payload["jti"], OtpChallenge.user_id == user.id,
        OtpChallenge.expires_at > datetime.datetime.utcnow(),
        OtpChallenge.consumed.is_(False), OtpChallenge.attempts < 5,
        db.query(User.id).filter(
            User.id == OtpChallenge.user_id, User.token_version == payload["tv"],
            User.totp_secret == user.totp_secret,
        ).exists(),
    )
    claimed = challenge.update(
        {OtpChallenge.consumed: True} if valid else {OtpChallenge.attempts: OtpChallenge.attempts + 1},
        synchronize_session=False,
    )
    db.commit()
    if not claimed:
        raise HTTPException(429, "Phiên xác thực đã dùng hoặc hết lượt thử. Vui lòng đăng nhập lại.")
    if not valid:
        record_failed_attempt(key)
        raise HTTPException(401, "Mã xác thực không chính xác.")
    clear_failed_attempts(key)
    if user.token_version != payload["tv"]:
        raise HTTPException(401, "Phiên xác thực đã hết hiệu lực.")
    return session_response(user, request, response)


@router.post("/2fa/setup")
def setup_totp(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.totp_enabled:
        raise HTTPException(409, "Xác thực hai bước đã được bật.")
    secret = pyotp.random_base32()
    updated = db.query(User).filter(
        User.id == user.id, User.totp_secret.is_(None), User.token_version == user.token_version,
    ).update({User.totp_pending_secret: secret}, synchronize_session=False)
    if not updated:
        raise HTTPException(409, "Thiết lập đã thay đổi. Vui lòng thử lại.")
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Bình An Mart")
    png = io.BytesIO()
    qrcode.make(uri).save(png, format="PNG")
    response.headers["Cache-Control"] = "no-store"
    return {"secret": secret, "otpauth_uri": uri,
            "qr_image": "data:image/png;base64," + base64.b64encode(png.getvalue()).decode("ascii")}


@router.post("/2fa/confirm", response_model=TokenResponse)
def confirm_totp(req: OtpCode, request: Request, response: Response,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = user.totp_pending_secret
    if user.totp_enabled or not secret or not pyotp.TOTP(secret).verify(req.code, valid_window=1):
        raise HTTPException(400, "Mã xác thực không chính xác hoặc chưa bắt đầu thiết lập.")
    changed = db.query(User).filter(
        User.id == user.id, User.totp_secret.is_(None), User.totp_pending_secret == secret,
        User.token_version == user.token_version,
    ).update({User.totp_secret: secret, User.totp_pending_secret: None,
              User.token_version: User.token_version + 1}, synchronize_session=False)
    if not changed:
        raise HTTPException(409, "Thiết lập đã thay đổi. Vui lòng thử lại.")
    db.commit()
    return session_response(user, request, response)


@router.post("/2fa/disable", response_model=TokenResponse)
def disable_totp(req: OtpDisable, request: Request, response: Response,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = f"disable-otp:{user.id}"
    check_login_rate_limit(key, "thông tin xác thực")
    if (not user.totp_enabled or not verify_password(req.password, user.password_hash)
            or not pyotp.TOTP(user.totp_secret).verify(req.code, valid_window=1)):
        record_failed_attempt(key)
        raise HTTPException(400, "Mật khẩu hoặc mã xác thực không chính xác.")
    changed = db.query(User).filter(
        User.id == user.id, User.token_version == user.token_version,
    ).update({User.totp_secret: None, User.totp_pending_secret: None,
              User.token_version: User.token_version + 1}, synchronize_session=False)
    if not changed:
        raise HTTPException(409, "Phiên đăng nhập đã thay đổi.")
    db.commit()
    clear_failed_attempts(key)
    return session_response(user, request, response)

@router.post("/logout")
def logout_user(request: Request, response: Response):
    response.delete_cookie(key="access_token", secure=secure_cookie(request))
    return {"success": True, "message": "Đã đăng xuất thành công"}

@router.get("/me", response_model=UserResponse)
def get_current_user_profile(user: User = Depends(get_current_user)):
    return user

@router.post("/change-password")
def change_user_password(
    req: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_password(req.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu cũ không chính xác!")

    if req.old_password == req.new_password:
        raise HTTPException(status_code=400, detail="Mật khẩu mới không được trùng với mật khẩu cũ!")

    current_user.password_hash = hash_password(req.new_password)
    revoke_sessions(current_user)  # Logs out every other device that had the old password.
    db.commit()

    # This device stays signed in with a fresh token.
    return {
        "success": True,
        "message": "Đổi mật khẩu thành công! Các thiết bị khác đã bị đăng xuất.",
        "access_token": issue_session(current_user, request, response)
    }

@router.post("/forgot-password")
def forgot_password_request(
    req: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.email == req.email.lower()).first()
    if not user:
        return FORGOT_PASSWORD_RESPONSE

    token = secrets.token_urlsafe(32)
    user.reset_token = token
    user.reset_token_expiry = datetime.datetime.utcnow() + datetime.timedelta(minutes=15)
    db.commit()

    # Log in audit trail
    audit = AuditLog(
        event_type="PASSWORD_RESET_REQUESTED",
        user_id=user.id,
        details=f"Generated password reset token for {user.email}"
    )
    db.add(audit)
    db.commit()

    # No mail service in this prototype: the server log stands in for the email.
    logger.warning("[SIMULATED EMAIL] Password reset token for %s: %s", user.email, token)

    return FORGOT_PASSWORD_RESPONSE

@router.post("/reset-password")
def reset_password_submit(
    req: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    now = datetime.datetime.utcnow()
    user = db.query(User).filter(
        User.reset_token == req.reset_token,
        User.reset_token_expiry > now
    ).first()

    if not user:
        raise HTTPException(status_code=400, detail="Mã token khôi phục không hợp lệ hoặc đã hết hạn!")

    user.password_hash = hash_password(req.new_password)
    revoke_sessions(user)
    user.reset_token = None
    user.reset_token_expiry = None
    db.commit()

    return {"success": True, "message": "Đặt lại mật khẩu thành công! Bạn có thể đăng nhập bằng mật khẩu mới."}
