import os
import secrets
from pathlib import Path

SECRET_KEY_FILE = Path(__file__).resolve().parent.parent / ".secret_key"


def load_secret_key() -> str:
    """Uses SECRET_KEY if set, else a random key kept in a git-ignored file so logins survive restarts."""
    key = os.getenv("SECRET_KEY")
    if key:
        return key
    if SECRET_KEY_FILE.exists():
        return SECRET_KEY_FILE.read_text(encoding="utf-8").strip()
    key = secrets.token_urlsafe(48)
    SECRET_KEY_FILE.write_text(key, encoding="utf-8")
    return key


class Settings:
    PROJECT_NAME: str = "Secure Multi-Vendor E-Commerce with Anti-Tamper QR & Escrow Verification"
    PROJECT_VERSION: str = "1.0.0"
    SECRET_KEY: str = load_secret_key()
    CORS_ORIGINS: list = os.getenv("CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",")
    QR_TOKEN_MAX_AGE_DAYS: int = 90
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./ecommerce_escrow.db")
    DEFAULT_COMMISSION_RATE: float = 0.05  # 5% sàn giao dịch
    DEFAULT_SHIPPING_BASE_FEE: float = 15000.0  # 15,000 VND
    SHIPPING_PER_KM: float = 2000.0  # 2,000 VND / km
    MAX_SHIPPING_FEE: float = 50000.0  # Long-distance orders never pay more than this

settings = Settings()
