"""Vietnamese-friendly text search: "dien thoai", "ĐIỆN THOẠI" and "điện thoại" all match the same products.

SQLite's LIKE only folds the case of ASCII letters and knows nothing about diacritics, so every SQLite connection
gets a `vn_fold()` SQL function that lowercases and strips accents; queries compare the folded column against the
folded keyword. Other databases fall back to ILIKE.
"""
import sqlite3
import unicodedata

from sqlalchemy import event, func
from sqlalchemy.engine import Engine


def fold(text):
    if text is None:
        return None
    text = str(text).replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower()


@event.listens_for(Engine, "connect")
def _register_vn_fold(dbapi_connection, _record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.create_function("vn_fold", 1, fold, deterministic=True)


def escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def contains(column, keyword):
    """Case- and accent-insensitive `column LIKE %keyword%` (wildcards in the keyword are literal)."""
    from app.database import engine

    keyword = keyword.strip()
    if engine.dialect.name == "sqlite":
        return func.vn_fold(column).like(f"%{escape_like(fold(keyword))}%", escape="\\")
    return column.ilike(f"%{escape_like(keyword)}%", escape="\\")
