from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

# For SQLite, check_same_thread=False allows multi-threaded requests in FastAPI
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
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


def ensure_product_columns(bind):
    """create_all never alters existing tables, so older databases need this column added."""
    columns = {c["name"] for c in inspect(bind).get_columns("products")}
    if "original_price" in columns:
        return
    with bind.begin() as connection:
        connection.execute(text("ALTER TABLE products ADD COLUMN original_price FLOAT"))
        apply_demo_discounts(connection)
