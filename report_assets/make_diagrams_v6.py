"""Diagrams for report v6 (10 subsystems): use case, architecture, ERD, order state. Same style as make_diagrams.py."""
from make_diagrams import Canvas, INK, BLUE, PALE, ORANGE, GREEN, RED, GREY, font
import make_diagrams as md


def use_case():
    c = Canvas(2000, 1720)
    c.d.rounded_rectangle([300, 30, 1700, 1690], radius=18, outline=INK, width=3)
    c.text(1000, 62, "Sàn thương mại điện tử Bình An Mart", 28, True)
    w, h = 560, 78
    buyer = ["Tìm kiếm, lọc, xem sản phẩm", "Chọn biến thể, quản lý giỏ hàng", "Áp voucher, đặt hàng, thanh toán",
             "Theo dõi, huỷ đơn hàng", "Kiểm tra tem, nhận kiện", "Khiếu nại kèm ảnh",
             "Đánh giá kèm ảnh, hỏi đáp sản phẩm", "Đăng nhập, bật xác thực hai lớp"]
    shop = ["Hồ sơ gian hàng, gửi lại hồ sơ", "Sản phẩm, biến thể, tồn kho", "Xác nhận hoặc từ chối đơn",
            "Đóng gói, in tem QR", "Voucher shop, trả lời hỏi đáp", "Ví, thống kê doanh thu"]
    shipper = ["Xem kiện, chỉ đường", "Quét tem lấy hàng", "Báo thất bại, giao lại"]
    admin = ["Duyệt, từ chối, khoá gian hàng", "Kiểm duyệt đánh giá, hỏi đáp", "Voucher sàn, thống kê, hoa hồng",
             "Phân xử khiếu nại", "Nhật ký kiểm toán, điểm rủi ro"]
    lx, rx = 340, 1100
    bx, by, sx, sy = 150, 460, 150, 1290
    ax, shy, ay = 1850, 330, 1180
    c.actor(bx, by, "Người mua")
    c.actor(sx, sy, "Gian hàng")
    c.actor(ax, shy, "Tài xế")
    c.actor(ax, ay, "Quản trị viên")
    for i, s in enumerate(buyer + shop):
        y = 100 + i * 112
        src = (bx + 40, by - 20) if i < len(buyer) else (sx + 40, sy - 20)
        c.line(src, (lx, y + h / 2))
        c.ellipse(lx, y, w, h, s, size=22)
    for i, s in enumerate(shipper + admin):
        y = 140 + i * 175
        src = (ax - 40, shy - 20) if i < len(shipper) else (ax - 40, ay - 20)
        c.line(src, (rx + w, y + h / 2))
        c.ellipse(rx, y, w, h, s, size=22)
    c.save("uml_use_case_v6.png")


def architecture():
    c = Canvas(1800, 1160)
    layers = [
        (40, "TẦNG TRÌNH DIỄN (Trình duyệt và ứng dụng Android)", "#fff4ef", ORANGE,
         ["Cửa hàng\nNgười mua", "Kênh Người Bán", "Cổng Tài xế\n(PWA)", "Quản trị sàn", "Ứng dụng Flutter\n(3 vai trò)"]),
        (420, "TẦNG NGHIỆP VỤ (FastAPI: Router - Service - Dependency) – 10 phân hệ", PALE, BLUE,
         ["1. Auth, OTP", "2. Catalog", "3. Search", "4. Voucher", "5. Order",
          "6. Payment, Ký quỹ", "7. Shipping", "8. Seller", "9. Review, Hỏi đáp", "10. Admin, Khiếu nại"]),
        (860, "TẦNG DỮ LIỆU (SQLAlchemy ORM)", "#ecfdf5", GREEN,
         ["SQLite\n(ecommerce_escrow.db)", "21 bảng dữ liệu", "Ảnh danh mục và\nảnh tải lên"]),
    ]
    for y, title, fill, line, items in layers:
        height = 340 if len(items) == 10 else 260
        c.d.rounded_rectangle([40, y, 1760, y + height], radius=18, fill=fill, outline=line, width=4)
        c.text(900, y + 36, title, 28, True, line)
        cols = 5 if len(items) == 10 else len(items)
        bw = (1640 - (cols - 1) * 24) / cols
        for i, s in enumerate(items):
            row, col = divmod(i, cols)
            x = 80 + col * (bw + 24)
            by = y + 78 + row * 118
            c.box(x, by, bw, 104 if len(items) == 10 else 150, s, fill="white", outline=line, size=25)
    c.arrow((900, 300), (900, 420))
    c.label(900, 358, "HTTPS, REST/JSON, JWT", 24)
    c.arrow((900, 760), (900, 860))
    c.label(900, 808, "Giao dịch ORM, cập nhật có điều kiện", 24)
    c.save("architecture_v6.png")


def erd():
    c = Canvas(2000, 1720)
    w = 450
    tables = {
        "users": (40, 40, ["id (PK), email, role", "totp_secret, token_version"]),
        "shops": (530, 40, ["id (PK), owner_id (FK)", "status, commission_rate", "wallet_balance, shop_secret"]),
        "vouchers": (1020, 40, ["id (PK), shop_id (FK)", "code, scope, type, value", "usage_limit, used_count"]),
        "voucher_usages": (1510, 40, ["id (PK)", "voucher_id, user_id (FK)"]),
        "categories": (40, 360, ["id (PK), name", "parent_id (FK)"]),
        "products": (530, 360, ["id (PK), shop_id (FK)", "category_id (FK)", "price, stock, is_visible"]),
        "product_variants": (1020, 360, ["id (PK), product_id (FK)", "name, sku, price, stock"]),
        "stock_changes": (1510, 360, ["id (PK), product_id", "variant_id, delta", "reason, user_id"]),
        "product_questions": (40, 700, ["id (PK), product_id (FK)", "question, answer", "moderation_status"]),
        "orders": (530, 700, ["id (PK), buyer_id, shop_id", "status, confirmed_at", "discounts, final_amount"]),
        "order_items": (1020, 700, ["id (PK), order_id (FK)", "product_id, variant_id", "quantity, unit_price"]),
        "reviews": (1510, 700, ["id (PK), product_id", "order_id (FK), rating", "media_urls, moderation_status"]),
        "packages": (40, 1040, ["id (PK), order_id (FK)", "package_token_hash, salt", "qr_code_data, status"]),
        "escrow_wallets": (530, 1040, ["id (PK), order_id (FK)", "amount, commission_fee", "net_payout, status"]),
        "wallet_transactions": (1020, 1040, ["id (PK), shop_id", "order_id, amount", "transaction_type"]),
        "disputes": (1510, 1040, ["id (PK), order_id (FK)", "reporter_id, reason", "status"]),
    }
    rel = [("users", "shops", "1-1"), ("shops", "vouchers", "1-N"), ("vouchers", "voucher_usages", "1-N"),
           ("shops", "products", "1-N"), ("categories", "products", "1-N"), ("products", "product_variants", "1-N"),
           ("product_variants", "stock_changes", "1-N"), ("products", "product_questions", "1-N"),
           ("orders", "order_items", "1-N"), ("orders", "packages", "1-1"), ("orders", "escrow_wallets", "1-1"),
           ("escrow_wallets", "wallet_transactions", "1-N"), ("order_items", "reviews", "1-1"),
           ("orders", "disputes", "1-N")]

    def hh(n):
        return 52 + 34 * len(tables[n][2]) + 12

    def center(n):
        x, y, _ = tables[n]
        return x + w / 2, y + hh(n) / 2

    for a, b, lab in rel:
        p, q = center(a), center(b)
        c.line(p, q, GREY, 3)
        c.label((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, lab, 21, BLUE, True)
    for name, (x, y, fields) in tables.items():
        c.d.rounded_rectangle([x, y, x + w, y + hh(name)], radius=12, fill="white", outline=BLUE, width=3)
        c.d.rounded_rectangle([x, y, x + w, y + 52], radius=12, fill=BLUE)
        c.text(x + w / 2, y + 26, name, 24, True, "white")
        for i, f in enumerate(fields):
            c.d.text((x + 16, y + 62 + i * 34), f, font=font(21), fill=INK)
    c.text(1000, 1300, "Các bảng phụ trợ không vẽ: order_status_history, audit_logs, voucher_usage_orders,", 22, False, GREY)
    c.text(1000, 1336, "content_reports, otp_challenges. orders còn tham chiếu users (buyer_id) và shops (shop_id).", 22, False, GREY)
    c.img = c.img.crop((0, 0, 2000, 1380))
    c.save("uml_erd_v6.png")


def state_machine():
    """Same layout as make_diagrams.state_machine with the seller's confirm/reject step."""
    md_state = md.state_machine
    import types
    src = md_state.__code__
    # Re-run the original drawing, then relabel through a small patch on Canvas.label.
    orig_label = Canvas.label

    def label(self, cx, cy, s, size=20, fill=INK, bold=False):
        s = {"Shop đóng gói": "Shop xác nhận,\nđóng gói", "Hủy đơn": "Huỷ đơn /\nShop từ chối",
             "Hủy trước khi lấy": "Huỷ trước khi lấy"}.get(s, s)
        return orig_label(self, cx, cy, s, size, fill, bold)

    orig_save = Canvas.save
    Canvas.label = label
    Canvas.save = lambda self, name: orig_save(self, "uml_state_v6.png")
    try:
        md_state()
    finally:
        Canvas.label = orig_label
        Canvas.save = orig_save


if __name__ == "__main__":
    use_case()
    architecture()
    erd()
    state_machine()
    print("ok")
