# SECURE MULTI-VENDOR E-COMMERCE PLATFORM v2.0
## End-to-End Anti-Tamper Packaging & Escrow Verification System

> Sản phẩm mẫu của đồ án môn Công nghệ Phần mềm: sàn thương mại điện tử đa gian hàng **AnTâm Mart**. Sàn giữ tiền (ký quỹ) cho đến khi người mua quét tem QR xác nhận đã nhận hàng; tem được ký bằng **HMAC-SHA256**; thông tin cá nhân được che trên vận đơn; các thao tác quan trọng được ghi nhật ký.
>
> **Giới hạn:** tem chứng minh kiện đúng đơn và đúng Shop, không chứng minh hàng bên trong còn nguyên. Thanh toán và vận chuyển được giả lập.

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

| Module | Tên Module | Thư Mục Phụ Trách | Các Tính Năng Chính |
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
- **Tối ưu hiển thị**: Phân trang, nút *"Xem thêm sản phẩm"*, và tìm kiếm autocomplete tức thì.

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

### Bước 3: Chạy bộ kiểm thử tự động
```powershell
.\venv\Scripts\python.exe -m pytest --cov=app
```
38 ca kiểm thử (đầu cuối, xác thực tem, mô phỏng tấn công, cửa hàng), độ phủ 86%. `conftest.py` buộc kiểm thử chạy trên cơ sở dữ liệu tạm nên không ảnh hưởng dữ liệu thật.

Đo thời gian phản hồi khi máy chủ đang chạy:
```powershell
.\venv\Scripts\python.exe tests\perf_measure.py http://127.0.0.1:8000
```

### Ghi chú khi chạy
- **Camera:** trình duyệt chỉ cho dùng camera trên `localhost` hoặc HTTPS. Để thử trên điện thoại, cần một đường dẫn HTTPS (ví dụ ngrok hoặc Cloudflare Tunnel). Không có camera thì dùng nút **Sao Chép Mã Token** ở vận đơn của Shop rồi dán vào ô nhập mã.
- **Ứng dụng tài xế:** mở `/shipper` trên điện thoại qua HTTPS rồi chọn "Thêm vào màn hình chính" để cài dạng PWA.
- **Quên mật khẩu:** chưa gửi email thật, token được ghi vào log của máy chủ.
- **Khóa bí mật:** lần chạy đầu tự sinh tệp `.secret_key` (không đưa lên Git); có thể đặt qua biến môi trường `SECRET_KEY`.
- **Sơ đồ UML:** chạy `report_assets/make_diagrams.py` để vẽ lại.
