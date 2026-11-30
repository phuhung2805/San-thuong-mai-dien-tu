"""Draws the UML and architecture diagrams used in the report and slides into this folder."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent
FONT = "C:/Windows/Fonts/arial.ttf"
BOLD = "C:/Windows/Fonts/arialbd.ttf"
INK, BLUE, PALE, ORANGE, GREEN, RED, GREY = "#1e293b", "#2b6cb0", "#ebf4ff", "#e8511f", "#047857", "#b91c1c", "#64748b"


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


class Canvas:
    def __init__(self, w, h):
        self.img = Image.new("RGB", (w, h), "white")
        self.d = ImageDraw.Draw(self.img)

    def text(self, cx, cy, s, size=24, bold=False, fill=INK):
        lines = s.split("\n")
        f = font(size, bold)
        lh = size + 8
        y = cy - lh * len(lines) / 2
        for line in lines:
            w = self.d.textlength(line, font=f)
            self.d.text((cx - w / 2, y), line, font=f, fill=fill)
            y += lh

    def box(self, x, y, w, h, s, fill=PALE, outline=BLUE, size=24, bold=False, color=INK, radius=14):
        self.d.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill, outline=outline, width=3)
        self.text(x + w / 2, y + h / 2, s, size, bold, color)

    def ellipse(self, x, y, w, h, s, size=23):
        self.d.ellipse([x, y, x + w, y + h], fill=PALE, outline=BLUE, width=3)
        self.text(x + w / 2, y + h / 2, s, size)

    def line(self, p1, p2, fill=GREY, width=3, dash=False):
        if not dash:
            self.d.line([p1, p2], fill=fill, width=width)
            return
        steps = int(max(abs(p2[0] - p1[0]), abs(p2[1] - p1[1])) / 14) or 1
        for i in range(0, steps, 2):
            a = (p1[0] + (p2[0] - p1[0]) * i / steps, p1[1] + (p2[1] - p1[1]) * i / steps)
            b = (p1[0] + (p2[0] - p1[0]) * (i + 1) / steps, p1[1] + (p2[1] - p1[1]) * (i + 1) / steps)
            self.d.line([a, b], fill=fill, width=width)

    def arrow(self, p1, p2, fill=INK, width=3, dash=False, head=16):
        self.line(p1, p2, fill, width, dash)
        import math
        ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        left = (p2[0] - head * math.cos(ang - 0.45), p2[1] - head * math.sin(ang - 0.45))
        right = (p2[0] - head * math.cos(ang + 0.45), p2[1] - head * math.sin(ang + 0.45))
        self.d.polygon([p2, left, right], fill=fill)

    def label(self, cx, cy, s, size=20, fill=INK, bold=False):
        f = font(size, bold)
        lines = s.split("\n")
        w = max(self.d.textlength(l, font=f) for l in lines)
        h = (size + 6) * len(lines)
        self.d.rectangle([cx - w / 2 - 5, cy - h / 2 - 2, cx + w / 2 + 5, cy + h / 2 + 2], fill="white")
        self.text(cx, cy, s, size, bold, fill)

    def actor(self, cx, cy, name):
        d = self.d
        d.ellipse([cx - 24, cy - 90, cx + 24, cy - 42], outline=INK, width=4, fill="white")
        d.line([(cx, cy - 42), (cx, cy + 20)], fill=INK, width=4)
        d.line([(cx - 38, cy - 20), (cx + 38, cy - 20)], fill=INK, width=4)
        d.line([(cx, cy + 20), (cx - 30, cy + 70)], fill=INK, width=4)
        d.line([(cx, cy + 20), (cx + 30, cy + 70)], fill=INK, width=4)
        self.text(cx, cy + 100, name, 26, True)

    def save(self, name):
        self.img.save(OUT / name)


def use_case():
    c = Canvas(1900, 1400)
    c.d.rounded_rectangle([290, 30, 1610, 1370], radius=18, outline=INK, width=3)
    c.text(950, 62, "Sàn thương mại điện tử Bình An Mart", 28, True)
    w, h = 500, 92
    left_x, right_x = 340, 1060
    buyer = ["Tìm kiếm, xem sản phẩm", "Quản lý giỏ hàng, đặt hàng", "Theo dõi và hủy đơn hàng",
             "Kiểm tra tem, nhận kiện", "Gửi khiếu nại kèm ảnh", "Đánh giá sản phẩm đã mua"]
    shop = ["Quản lý sản phẩm, tồn kho", "Đóng gói, in tem QR", "Xem ví và lịch sử giao dịch"]
    shipper = ["Xem đơn, chỉ đường", "Quét tem lấy hàng", "Báo thất bại, giao lại"]
    admin = ["Xem thống kê toàn sàn", "Phân xử khiếu nại", "Xem nhật ký kiểm toán", "Tính điểm rủi ro gian lận"]
    bx, sx = 150, 1750
    by, shy, sy, ay = 370, 1090, 340, 980
    c.actor(bx, by, "Người mua")
    c.actor(bx, shy, "Gian hàng")
    c.actor(sx, sy, "Tài xế")
    c.actor(sx, ay, "Quản trị viên")
    for i, s in enumerate(buyer + shop):
        y = 110 + i * 138
        c.line((bx + 40 if i < 6 else bx + 40, by - 20 if i < 6 else shy - 20), (left_x, y + h / 2))
        c.ellipse(left_x, y, w, h, s)
    for i, s in enumerate(shipper + admin):
        y = 150 + i * 170
        c.line((sx - 40, sy - 20 if i < 3 else ay - 20), (right_x + w, y + h / 2))
        c.ellipse(right_x, y, w, h, s)
    c.save("uml_use_case.png")


def architecture():
    c = Canvas(1800, 1160)
    layers = [
        (40, "TẦNG TRÌNH DIỄN (Trình duyệt)", "#fff4ef", ORANGE,
         ["Cửa hàng\nNgười mua", "Kênh Người Bán", "Ứng dụng Tài xế\n(PWA)", "Quản trị sàn"]),
        (420, "TẦNG NGHIỆP VỤ (FastAPI: Router - Service - Dependency)", PALE, BLUE,
         ["Xác thực, RBAC", "Gian hàng", "Tài xế", "Người mua", "Đơn hàng",
          "Ký quỹ", "Tìm kiếm", "Khiếu nại", "Đánh giá", "Quản trị"]),
        (860, "TẦNG DỮ LIỆU (SQLAlchemy ORM)", "#ecfdf5", GREEN,
         ["SQLite\n(ecommerce_escrow.db)", "12 bảng dữ liệu", "Tệp ảnh tải lên\n(static/uploads)"]),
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
    c.label(900, 358, "HTTP/JSON, JWT", 24)
    c.arrow((900, 760), (900, 860))
    c.label(900, 808, "Giao dịch ORM", 24)
    c.save("architecture.png")


def erd():
    c = Canvas(1900, 1300)
    tables = {
        "users": (60, 60, ["id (PK)", "email, password_hash", "role, fraud_score, token_version"]),
        "shops": (690, 60, ["id (PK)", "owner_id (FK)", "shop_secret, wallet_balance"]),
        "products": (1330, 60, ["id (PK)", "shop_id (FK)", "price, original_price, stock"]),
        "orders": (690, 420, ["id (PK)", "buyer_id, shop_id (FK)", "status, final_amount"]),
        "order_items": (1330, 420, ["id (PK)", "order_id, product_id (FK)", "quantity, unit_price"]),
        "packages": (60, 420, ["id (PK)", "order_id, shipper_id (FK)", "qr_code_data, status"]),
        "escrow_wallets": (690, 780, ["id (PK)", "order_id, shop_id (FK)", "amount, status, release_at"]),
        "wallet_transactions": (1330, 780, ["id (PK)", "shop_id, order_id (FK)", "amount, balance_after"]),
        "disputes": (60, 780, ["id (PK)", "order_id, reporter_id (FK)", "reason, status"]),
        "reviews": (1330, 1060, ["id (PK)", "product_id, order_id (FK)", "rating, comment"]),
        "order_status_history": (690, 1060, ["id (PK)", "order_id (FK)", "old_status, new_status"]),
        "audit_logs": (60, 1060, ["id (PK)", "order_id, user_id", "event_type, details"]),
    }
    w, h = 510, 190
    rel = [
        ("users", "shops", "1 - N"), ("shops", "products", "1 - N"), ("shops", "orders", "1 - N"),
        ("users", "packages", "1 - N"), ("orders", "packages", "1 - 1"), ("orders", "order_items", "1 - N"),
        ("products", "order_items", "1 - N"), ("orders", "escrow_wallets", "1 - 1"), ("orders", "disputes", "1 - N"),
    ]
    center = lambda n: (tables[n][0] + w / 2, tables[n][1] + h / 2)
    for a, b, lab in rel:
        p, q = center(a), center(b)
        c.line(p, q, GREY, 3)
        if lab:
            c.label((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, lab, 22, BLUE, True)
    for name, (x, y, fields) in tables.items():
        hh = 170 if y == 1060 else h
        c.d.rounded_rectangle([x, y, x + w, y + hh], radius=12, fill="white", outline=BLUE, width=3)
        c.d.rounded_rectangle([x, y, x + w, y + 52], radius=12, fill=BLUE)
        c.text(x + w / 2, y + 26, name, 25, True, "white")
        for i, f in enumerate(fields):
            c.d.text((x + 18, y + 62 + i * 33 if hh == 170 else y + 72 + i * 36), f, font=font(23), fill=INK)
    c.text(950, 1265, "wallet_transactions, order_status_history, reviews và audit_logs cùng tham chiếu đến orders (và shops, products, users)", 23, False, GREY)
    c.save("uml_erd.png")


def state_machine():
    c = Canvas(1900, 1040)
    W, H = 300, 96
    pos = {
        "PENDING": (60, 120), "PAID_ESCROW": (60, 400), "PACKED": (520, 260), "IN_TRANSIT": (980, 260),
        "DELIVERED_VERIFIED": (1500, 260), "DELIVERY_FAILED": (980, 560), "DISPUTED": (1500, 560),
        "CANCELLED": (520, 840), "COMPLETED": (1500, 840),
    }
    names = {
        "PENDING": "PENDING\nChờ COD", "PAID_ESCROW": "PAID_ESCROW\nSàn giữ tiền", "PACKED": "PACKED\nĐã dán tem",
        "IN_TRANSIT": "IN_TRANSIT\nĐang giao", "DELIVERED_VERIFIED": "DELIVERED_VERIFIED\nĐã nhận, kiểm tra hàng",
        "DELIVERY_FAILED": "DELIVERY_FAILED\nGiao thất bại", "DISPUTED": "DISPUTED\nĐang khiếu nại",
        "CANCELLED": "CANCELLED\nHủy, hoàn tiền", "COMPLETED": "COMPLETED\nĐã giải ngân",
    }
    edge = lambda n, side: {
        "r": (pos[n][0] + W, pos[n][1] + H / 2), "l": (pos[n][0], pos[n][1] + H / 2),
        "t": (pos[n][0] + W / 2, pos[n][1]), "b": (pos[n][0] + W / 2, pos[n][1] + H),
    }[side]
    arrows = [
        ("PENDING", "r", "PACKED", "t", "Shop đóng gói", (440, 190)),
        ("PAID_ESCROW", "r", "PACKED", "b", "Shop đóng gói", (440, 400)),
        ("PACKED", "r", "IN_TRANSIT", "l", "Tài xế quét tem", (900, 270)),
        ("IN_TRANSIT", "r", "DELIVERED_VERIFIED", "l", "Khách quét tem", (1390, 270)),
        ("IN_TRANSIT", "b", "DELIVERY_FAILED", "t", "Báo thất bại", (1130, 450)),
        ("IN_TRANSIT", "b", "DISPUTED", "l", "Khiếu nại", (1340, 490)),
        ("DELIVERED_VERIFIED", "b", "DISPUTED", "t", "Khiếu nại", (1650, 450)),
        ("DISPUTED", "b", "COMPLETED", "t", "Bác khiếu nại\n(đã nhận kiện)", (1640, 745)),
        ("DISPUTED", "b", "CANCELLED", "r", "Chấp nhận, hoàn tiền", (1180, 800)),
        ("PACKED", "b", "CANCELLED", "t", "Hủy trước khi lấy", (670, 600)),
        ("PAID_ESCROW", "b", "CANCELLED", "l", "Hủy đơn", (300, 720)),
    ]
    for a, sa, b, sb, lab, lp in arrows:
        c.arrow(edge(a, sa), edge(b, sb))
    # Inspection window ends: buyer confirms or the deadline passes without a dispute.
    c.line((1800, 290), (1868, 290), INK)
    c.line((1868, 290), (1868, 905), INK)
    c.arrow((1868, 905), (1800, 905))
    # A failed delivery can be attempted again.
    c.arrow((1040, 560), (1040, 356))
    for a, sa, b, sb, lab, lp in arrows:
        c.label(lp[0], lp[1], lab, 22, BLUE)
    c.label(1820, 470, "Xác nhận\nhoặc\nhết hạn", 20, BLUE)
    c.label(985, 470, "Giao lại", 22, BLUE)
    c.text(1000, 1000, "Bác khiếu nại khi kiện chưa giao xong: đơn trở lại trạng thái trước đó, sàn tiếp tục giữ tiền", 21, False, GREY)
    for n, (x, y) in pos.items():
        terminal = n in ("CANCELLED", "COMPLETED")
        c.box(x, y, W, H, names[n], fill="#f1f5f9" if terminal else PALE, outline=GREY if terminal else BLUE, size=21)
    c.d.ellipse([190, 30, 230, 70], fill=INK)
    c.arrow((210, 70), (210, 120))
    c.label(355, 50, "Đặt hàng COD", 22, BLUE)
    c.line((30, 50), (190, 50), INK)
    c.line((30, 50), (30, 448), INK)
    c.arrow((30, 448), (60, 448))
    c.label(112, 300, "Đặt hàng\ntrả trước", 22, BLUE)
    c.save("uml_state.png")


def sequence():
    c = Canvas(1900, 1560)
    parts = [("Người mua", 180), ("Gian hàng", 640), ("Tài xế", 1100), ("Máy chủ\n(FastAPI + Ký quỹ)", 1640)]
    for name, x in parts:
        c.box(x - 150, 30, 300, 90, name, bold=True, size=25)
        c.line((x, 120), (x, 1530), GREY, 3, dash=True)
    B, S, D, M = 180, 640, 1100, 1640
    msgs = [
        (B, M, "1. Đặt hàng, tách đơn theo shop", False),
        (M, B, "2. Sàn giữ tiền (HELD; đơn COD: AWAITING_COD)", True),
        (S, M, "3. Đóng gói đơn hàng", False),
        (M, S, "4. Tạo mã HMAC-SHA256, trả tem QR", True),
        (D, M, "5. Quét tem lấy hàng (Handshake 1)", False),
        (M, D, "6. Tem đúng đơn: IN_TRANSIT", True),
        (D, B, "7. Giao kiện đến người mua", False),
        (B, M, "8. Kiểm tra tem (không đổi trạng thái, không chuyển tiền)", False),
        (M, B, "9. Tem hợp lệ: đúng đơn, đúng Shop, số tiền COD", True),
        (B, M, "10. Nhận kiện (Handshake 2)", False),
        (M, B, "11. DELIVERED_VERIFIED, sàn giữ tiền thêm 3 ngày", True),
        (B, B, "12. Mở hộp, quay video, kiểm tra hàng", False),
        (B, M, "13. Xác nhận đúng hàng (hoặc hết hạn không khiếu nại)", False),
        (M, M, "14. Giải ngân một lần: trừ 5% phí, cộng ví Shop, COMPLETED", False),
    ]
    y = 170
    for a, b, text, reply in msgs:
        if a == b:
            side = 1 if a < 900 else -1
            c.line((a, y), (a + side * 70, y), INK)
            c.line((a + side * 70, y), (a + side * 70, y + 44), INK)
            c.arrow((a + side * 70, y + 44), (a, y + 44))
            f = font(22)
            tw = c.d.textlength(text, font=f)
            tx = a + side * (90 + tw / 2)
            c.label(tx, y + 22, text, 22)
            y += 100
        else:
            c.arrow((a, y), (b, y), INK, 3, dash=reply)
            c.label((a + b) / 2, y - 22, text, 22)
            y += 92
    c.label(950, 1515, "Trong thời gian kiểm tra, nếu hàng có vấn đề: người mua khiếu nại, tiền bị đóng băng và Admin phân xử", 22, GREY)
    c.save("uml_sequence.png")


if __name__ == "__main__":
    use_case()
    architecture()
    erd()
    state_machine()
    sequence()
