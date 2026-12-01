from contextlib import nullcontext

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings
import app.textsearch  # noqa: F401  registers vn_fold() on every SQLite connection

# For SQLite, check_same_thread=False allows multi-threaded requests in FastAPI
database_url = make_url(settings.DATABASE_URL)
engine = create_engine(
    database_url,
    connect_args={"check_same_thread": False} if database_url.get_backend_name() == "sqlite" else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def apply_demo_discounts(connection):
    """Gives demo products a list price: 4 in 5 get a 10-40% discount, chosen by id."""
    connection.execute(text("""
        UPDATE products
        SET original_price = ROUND(price / (1 - (id % 5) * 0.1) / 1000) * 1000
        WHERE original_price IS NULL AND id % 5 > 0
    """))


def _columns(bind, table):
    return {c["name"] for c in inspect(bind).get_columns(table)}


def ensure_product_columns(bind):
    """create_all never alters existing tables, so older databases need this column added."""
    if "original_price" in _columns(bind, "products"):
        return
    with (nullcontext(bind) if isinstance(bind, Connection) else bind.begin()) as connection:
        connection.execute(text("ALTER TABLE products ADD COLUMN original_price FLOAT"))
        apply_demo_discounts(connection)


# Columns added after the first release: (table, column, SQL type and default).
LATER_COLUMNS = [
    ("users", "token_version", "INTEGER NOT NULL DEFAULT 0"),
    ("escrow_wallets", "release_at", "DATETIME"),
    ("users", "totp_secret", "VARCHAR(64)"),
    ("users", "totp_pending_secret", "VARCHAR(64)"),
    ("products", "category_id", "INTEGER REFERENCES categories(id)"),
    ("order_items", "variant_id", "INTEGER REFERENCES product_variants(id)"),
    ("order_items", "variant_name", "VARCHAR(120)"),
    ("orders", "shop_discount", "FLOAT NOT NULL DEFAULT 0"),
    ("orders", "platform_discount", "FLOAT NOT NULL DEFAULT 0"),
    ("reviews", "moderation_status", "VARCHAR(16) NOT NULL DEFAULT 'PUBLIC'"),
    ("shops", "description", "TEXT"),
    ("shops", "phone", "VARCHAR(50)"),
    ("shops", "logo", "VARCHAR(2048)"),
    ("shops", "status", "VARCHAR(16) NOT NULL DEFAULT 'ACTIVE'"),
    ("shops", "reject_reason", "TEXT"),
    ("products", "is_visible", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ("orders", "confirmed_at", "TIMESTAMP"),
]


def ensure_columns(bind):
    """Brings a database made by an older version up to the current models."""
    ensure_product_columns(bind)
    tables = set(inspect(bind).get_table_names())
    for table, column, ddl in LATER_COLUMNS:
        if table in tables and column not in _columns(bind, table):
            with (nullcontext(bind) if isinstance(bind, Connection) else bind.begin()) as connection:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
