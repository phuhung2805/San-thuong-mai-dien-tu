import os
import secrets
from pathlib import Path

SECRET_KEY_FILE = Path(__file__).resolve().parent.parent / ".secret_key"
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()


def load_secret_key() -> str:
    """Uses SECRET_KEY if set, else a random key kept in a git-ignored file so logins survive restarts."""
    key = os.getenv("SECRET_KEY")
    if key and key.strip():
        return key
    if APP_ENV == "production":
        raise RuntimeError("SECRET_KEY must be set when APP_ENV=production.")
    if SECRET_KEY_FILE.exists():
        return SECRET_KEY_FILE.read_text(encoding="utf-8").strip()
    key = secrets.token_urlsafe(48)
    SECRET_KEY_FILE.write_text(key, encoding="utf-8")
    return key


class Settings:
    IS_PRODUCTION: bool = APP_ENV == "production"
    PORT: int = int(os.getenv("PORT", "8000"))
    PROJECT_NAME: str = "Secure Multi-Vendor E-Commerce with Anti-Tamper QR & Escrow Verification"
    PROJECT_VERSION: str = "1.0.0"
    SECRET_KEY: str = load_secret_key()
    CORS_ORIGINS: list[str] = [
        origin.strip() for origin in os.getenv(
            "CORS_ORIGINS", "" if APP_ENV == "production" else "http://localhost:8000,http://127.0.0.1:8000"
        ).split(",") if origin.strip()
    ]
    QR_TOKEN_MAX_AGE_DAYS: int = 90
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./ecommerce_escrow.db")
    ADMIN_DEMO_PASSWORD: str | None = os.getenv("ADMIN_DEMO_PASSWORD") or None
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR") or Path(__file__).resolve().parent / "static" / "uploads")
    DEFAULT_COMMISSION_RATE: float = 0.05  # 5% sàn giao dịch
    DEFAULT_SHIPPING_BASE_FEE: float = 15000.0  # 15,000 VND
    SHIPPING_PER_KM: float = 2000.0  # 2,000 VND / km
    MAX_SHIPPING_FEE: float = 50000.0  # Long-distance orders never pay more than this
    INSPECTION_DAYS: int = int(os.getenv("INSPECTION_DAYS", "3"))  # Buyer may dispute this long after receiving the parcel
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024

settings = Settings()
