# SECURE MULTI-VENDOR E-COMMERCE PLATFORM v2.0
## End-to-End Anti-Tamper Packaging & Escrow Verification System

> **Hệ Thống Mẫu Hoàn Chỉnh 100% (Full-Stack Production-Ready Prototype)** giải quyết triệt để vấn nạn **tráo ruột kiện hàng trong chuỗi cung ứng**, **lừa đảo đơn hàng COD**, và **rò rỉ dữ liệu cá nhân** thông qua công nghệ mã hóa tem QR động (**HMAC-SHA256**), giao thức xác thực 4 bên (**4-Party Role Handshake**), cơ chế tự động giải ngân ký quỹ (**Escrow**), và nhật ký kiểm toán bất biến (**Audit Trail**).

---

## 1. TỔNG QUAN KIẾN TRÚC & NÂNG CẤP 10 MODULES

```mermaid
sequenceDiagram
    autonumber
    actor Buyer as Khách Hàng (Buyer)
    actor Shop as Gian Hàng (Seller)
    actor Shipper as Tài Xế (Shipper)
    participant Platform as Sàn & Ký Quỹ Escrow (FastAPI)

    Buyer->>Platform: Đặt hàng đa gian hàng (Chọn món qua Checkbox)
    Platform->>Platform: Tự động tách đơn theo Shop & Khóa tiền vào Escrow (Status: HELD)
    Shop->>Platform: Đóng gói đơn hàng & Tạo tem QR động (HMAC-SHA256)
    Shop->>Shop: In tem vận đơn A6 (Waybill - che bảo mật SĐT & địa chỉ)
    Shipper->>Platform: [Handshake 1] Quét QR tại kho Shop (Phát âm thanh Beep)
    Platform->>Platform: Gói hàng: PICKED_UP, Đơn hàng: IN_TRANSIT, Ghi OrderStatusHistory
    Shipper->>Buyer: Vận chuyển đến khách (hoặc Báo Giao Thất Bại nếu không gặp)
    Buyer->>Platform: [Handshake 2] Quét tem QR bưu kiện bằng Camera (có bật Flash/Đổi cam)
    Platform->>Platform: Xác thực tem chính hãng -> Chuyển DELIVERED_VERIFIED
    Platform->>Platform: Tự động giải ngân Escrow: Trừ 5% phí sàn -> Nạp tiền vào ví Shop (Ghi WalletTransaction)
    Buyer->>Platform: Đánh giá kèm hình ảnh thực tế (Chặn nghiêm ngặt nếu chưa nhận hàng)
```

---

## 2. CHI TIẾT TÍNH NĂNG NÂNG CẤP THEO 10 TIỂU PHÂN HỆ

| Module | Tên Module | Thư Mục Phụ Trách | Các Tính Năng Đã Nâng Cấp Hoàn Chỉnh 100% |
|---|---|---|---|
| **Module 1** | **Identity & RBAC** | `app/modules/auth/` | • Chống Brute-Force Rate Limiting (tối đa 5 lần sai/phút/IP)<br>• API Đổi mật khẩu (`/change-password`)<br>• API Quên & Đặt lại mật khẩu với token mô phỏng (`/forgot-password`, `/reset-password`)<br>• Phân quyền RBAC 4 vai trò. |
| **Module 2** | **Seller & Anti-Tamper QR** | `app/modules/shop/` | • Upload & quản lý nhiều ảnh sản phẩm (`/upload-image`)<br>• Xuất & in tem vận đơn chuẩn kích thước nhãn A6 (105mm x 148mm)<br>• Cảnh báo & lọc sản phẩm sắp hết hàng (tồn kho &le; 5). |
| **Module 3** | **Shipper Dispatch App** | `app/modules/shipper/` | • Bộ lọc trạng thái: Chờ lấy kho, Đang giao, Đã giao, Giao thất bại<br>• Chức năng "Báo giao thất bại" cập nhật state machine (`DELIVERY_FAILED`)<br>• Hiệu ứng âm thanh **Beep (Web Audio API)** khi quét QR thành công. |
| **Module 4** | **Buyer Safe Verification** | `app/modules/buyer/` | • Giao diện Timeline trực quan vòng đời đơn hàng kèm mốc thời gian thực<br>• Nút bật/tắt đèn Flash và đổi camera trước/sau cho máy quét QR<br>• Banner cảnh báo bảo mật: yêu cầu quét QR trước khi giao tiền COD. |
| **Module 5** | **Cart & Multi-Vendor Split** | `app/modules/order/` | • Giỏ hàng có checkbox chọn từng món, phân tách tiền hàng & ship theo Shop<br>• Lưu trữ lịch sử chuyển trạng thái đơn hàng (`OrderStatusHistory`)<br>• Hủy đơn hàng trước khi lấy kho và tự động kích hoạt hoàn tiền ký quỹ. |
| **Module 6** | **Payment & Escrow Lock** | `app/modules/escrow/` | • Sổ theo dõi biến động số dư ví gian hàng (`WalletTransaction`)<br>• Modal thanh toán giả lập với mã QR Momo/VNPAY/VietQR động<br>• Tự động hoàn tiền ký quỹ (Refund) khi hủy đơn hoặc phân xử khiếu nại. |
| **Module 7** | **Discovery & Waybill Privacy**| `app/modules/discovery/`| • Tìm kiếm có autocomplete gợi ý từ khóa (debounced)<br>• Bộ lọc khoảng giá (min - max) và sắp xếp theo lượt bán, giá, khoảng cách<br>• Tự động che mờ (masking) số điện thoại (`091****678`) & địa chỉ trên mọi màn hình. |
| **Module 8** | **Anti-Fraud & Disputes** | `app/modules/dispute/` | • Form khiếu nại cho khách hàng kèm upload ảnh bưu kiện hỏng/rách tem<br>• Trang Admin phân xử khiếu nại (Hoàn tiền, Bác bỏ giải ngân Shop, Gắn cờ lừa đảo)<br>• Công thức tính điểm cảnh báo rủi ro (Fraud Score) tự động. |
| **Module 9** | **Verified Purchase Reviews** | `app/modules/review/` | • Cho phép đính kèm ảnh thực tế khi gửi đánh giá<br>• Tính và hiển thị điểm sao trung bình (`⭐ 4.8`) trên thẻ sản phẩm<br>• Guardrail chặn tuyệt đối đánh giá ảo (chỉ cho phép khi `DELIVERED_VERIFIED`). |
| **Module 10**| **Admin Dashboard & Audit** | `app/modules/admin/` | • Vẽ 2 biểu đồ trực quan (**Chart.js**): Dòng tiền sàn (GMV, Payout, Phí) & Tỷ lệ trạng thái đơn hàng<br>• Trang xem và tìm kiếm toàn bộ nhật ký kiểm toán (Audit Trail Log). |

---

## 3. TÀI KHOẢN MẪU & KHO DỮ LIỆU SÀN TMĐT (SEED DATA)

Mật khẩu chung cho tất cả tài khoản: **`Password123!`**

- **👑 Admin**: `admin@ecommerce.vn` (Giám sát toàn sàn, biểu đồ Chart.js, phân xử khiếu nại, xem Audit Log)
- **🚚 Shipper**: `shipper@fastship.vn` (Lê Văn Shipper - FastShip Super Express)
- **🛒 Buyer (Khách hàng)**: `buyer@customer.vn` (Phạm Thị Khách Hàng VIP)
- **🏪 Hệ thống 8 Gian Hàng đa vùng miền (Multi-Region Shops)**:
  1. `shop1@techstore.vn` - **TechStore Official Hà Nội** (Cầu Giấy, Hà Nội - Cách Buyer 0.59 km)
  2. `shop2@fashionhub.vn` - **FashionHub Lifestyle Sài Gòn** (Quận 1, TP. Hồ Chí Minh)
  3. `shop3@homeliving.vn` - **Gia Dụng Thông Minh Thái Nguyên** (TP. Thái Nguyên)
  4. `shop4@beautycare.vn` - **BeautyCare Center Đà Nẵng** (Hải Châu, Đà Nẵng)
  5. `shop5@bookworm.vn` - **Tiệm Sách Tri Thức Hoàn Kiếm** (Hoàn Kiếm, Hà Nội)
  6. `shop6@digitalzone.vn` - **Digital Zone Cần Thơ** (Ninh Kiều, Cần Thơ)
  7. `shop7@giftstationery.vn` - **Văn Phòng Phẩm & Quà Tặng Hải Phòng** (Ngô Quyền, Hải Phòng)
  8. `shop8@tienichbd.vn` - **Siêu Thị Tiện Ích Bình Dương** (Thủ Dầu Một, Bình Dương)

### Kho 1.305 Sản Phẩm Đa Dạng (5 Đại Danh Mục):
- **⚡ Điện tử & Công nghệ**: Tai nghe Sony, Apple AirPods, Bàn phím cơ Keychron, Chuột Logitech MX Master, Màn hình 4K, Củ sạc nhanh GaN...
- **👕 Thời trang nam & nữ**: Áo Polo pique, Áo thun Cotton Compact, Quần jean ống suông, Giày sneaker Biti's/Nike, Balo chống trộm, Đồng hồ Quartz...
- **🏠 Nhà cửa & Đời sống**: Bình giữ nhiệt inox 316 hiển thị nhiệt độ, Nồi chiên không dầu Rapid Air, Nồi cơm điện cao tần IH, Ghế công thái học lưới, Bàn nâng hạ...
- **💄 Mỹ phẩm & Chăm sóc cá nhân**: Sữa rửa mặt pH 5.5, Kem chống nắng SPF50+, Serum phục hồi B5 + HA, Tẩy da chết cà phê Đắk Lắk, Nước hoa EDP...
- **📚 Sách & Văn phòng phẩm**: Sách Clean Code, Designing Data-Intensive Applications, Tư Duy Nhanh Và Chậm, Đắc Nhân Tâm, Bút ký kim loại, Sổ da Vintage...
- **Tối ưu hiển thị**: Phân trang linh hoạt (12, 24, 48 SP/trang), nút *"Xem thêm sản phẩm"*, và tìm kiếm autocomplete tức thì.

---

## 4. HƯỚNG DẪN KHỞI CHẠY VÀ TRẢI NGHIỆM

### Bước 1: Khởi động Web Server
```powershell
.\venv\Scripts\python.exe run.py
```
Máy chủ khởi chạy tại:
- **Giao diện Web Portal**: [http://localhost:8000](http://localhost:8000)
- **Tài liệu Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)

### Bước 2: Nạp lại dữ liệu mẫu (Seed Data - 1.305 sản phẩm)
```powershell
.\venv\Scripts\python.exe seed_data.py
```

### Bước 3: Chạy toàn bộ bộ kiểm thử tự động (16 kịch bản)
```powershell
.\venv\Scripts\python.exe test_system_flow.py
```
*(16/16 bước kiểm thử từ đăng nhập, đổi mật khẩu, giỏ hàng checkbox, sinh tem A6, Handshake 1 có âm thanh beep, Handshake 2 giải ngân ví, báo giao thất bại, đến biểu đồ Chart.js và kho 1.305 sản phẩm đều đã chạy tự động thành công 100%).*
