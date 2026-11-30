"""Đổi mật khẩu tài khoản quản trị demo và thu hồi phiên đăng nhập cũ."""

from contextlib import closing
from datetime import datetime, timezone
import os
from getpass import getpass
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from dotenv import set_key
from sqlalchemy import func, update
from sqlalchemy.exc import SQLAlchemyError


ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
ADMIN_EMAIL = "admin@ecommerce.vn"
PASSWORD_KEY = "ADMIN_DEMO_PASSWORD"


def apply_admin_password(connection, password):
    from app.models import User, UserRole
    from app.security import hash_password

    if not password or len(password.encode("utf-8")) > 72:
        raise RuntimeError("Mật khẩu quản trị phải dài từ 1 đến 72 byte UTF-8.")
    result = connection.execute(
        update(User)
        .where(User.email == ADMIN_EMAIL, User.role == UserRole.ADMIN)
        .values(
            password_hash=hash_password(password),
            token_version=func.coalesce(User.token_version, 0) + 1,
            reset_token=None,
            reset_token_expiry=None,
        )
    )
    if result.rowcount != 1:
        raise RuntimeError(f"Cần đúng một tài khoản quản trị {ADMIN_EMAIL}.")


def backup_sqlite(source):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = source.with_name(f"{source.stem}.backup-{timestamp}-before-admin-password.db")
    # SQLite tạo bản sao nhất quán kể cả khi FastAPI đang mở cơ sở dữ liệu.
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        backup.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(backup)) as copy:
                db.backup(copy)
        except BaseException:
            backup.unlink(missing_ok=True)
            raise
    return backup


def rotate_password():
    os.chdir(ROOT)
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", "--", ".env"], cwd=ROOT, check=False
    )
    if ignored.returncode != 0:
        raise RuntimeError("Git chưa bỏ qua .env. Hãy kiểm tra .gitignore trước khi lưu mật khẩu.")

    from app.database import engine

    source = ROOT / "ecommerce_escrow.db"
    if engine.url.get_backend_name() == "sqlite":
        database = engine.url.database
        if not database or database == ":memory:":
            raise RuntimeError("Cần cấu hình cơ sở dữ liệu SQLite lưu trên đĩa.")
        source = Path(database).resolve()
    backup = backup_sqlite(source)
    print(f"Đã sao lưu cơ sở dữ liệu vào {backup}")

    password = secrets.token_urlsafe(32)
    with TemporaryDirectory(prefix=".admin-password-", dir=ROOT) as directory:
        original = Path(directory) / "original.env"
        staged = Path(directory) / "staged.env"
        encoding = "utf-8"
        if ENV_FILE.exists():
            shutil.copy2(ENV_FILE, original)
            shutil.copy2(original, staged)
            with original.open("rb") as existing:
                if existing.read(3) == b"\xef\xbb\xbf":
                    encoding = "utf-8-sig"
        else:
            staged.touch()
        set_key(staged, PASSWORD_KEY, password, quote_mode="never", encoding=encoding)

        # Nếu DB từ chối commit sau khi thay .env, khôi phục tệp cũ.
        replaced = False
        try:
            with engine.begin() as connection:
                apply_admin_password(connection, password)
                staged.replace(ENV_FILE)
                replaced = True
        except BaseException:
            if replaced:
                if original.exists():
                    original.replace(ENV_FILE)
                else:
                    ENV_FILE.unlink(missing_ok=True)
            raise

    print(f"Đã đổi mật khẩu {ADMIN_EMAIL} và thu hồi các phiên cũ.")
    print(f"Mật khẩu mới được lưu trong {ENV_FILE} (biến {PASSWORD_KEY}).")


def rotate_password_from_prompt():
    from app.database import engine

    if not sys.stdin.isatty():
        raise RuntimeError("Cần mở terminal tương tác để nhập mật khẩu.")
    password = getpass("Mật khẩu quản trị mới: ")
    if getpass("Nhập lại mật khẩu: ") != password:
        raise RuntimeError("Hai mật khẩu không khớp.")
    with engine.begin() as connection:
        apply_admin_password(connection, password)
    print(f"Đã đổi mật khẩu {ADMIN_EMAIL} và thu hồi các phiên cũ.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    try:
        if sys.argv[1:] == ["--prompt"]:
            rotate_password_from_prompt()
        elif not sys.argv[1:]:
            rotate_password()
        else:
            raise RuntimeError("Cách dùng: python set_admin_password.py [--prompt]")
    except (OSError, RuntimeError, sqlite3.Error) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        raise SystemExit(1)
    except SQLAlchemyError:
        print("Lỗi khi cập nhật cơ sở dữ liệu. Hãy kiểm tra kết nối và cột token_version.", file=sys.stderr)
        raise SystemExit(1)
