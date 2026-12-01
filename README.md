[![CI](https://github.com/phuhung2805/San-thuong-mai-dien-tu/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/phuhung2805/San-thuong-mai-dien-tu/actions/workflows/ci.yml)

# SECURE MULTI-VENDOR E-COMMERCE PLATFORM v2.0
## End-to-End Anti-Tamper Packaging & Escrow Verification System

> Sản phẩm mẫu của đồ án môn Công nghệ Phần mềm: sàn thương mại điện tử đa gian hàng **Bình An Mart**. Sàn giữ tiền (ký quỹ) cho đến khi người mua quét tem QR xác nhận đã nhận hàng; tem được ký bằng **HMAC-SHA256**; thông tin cá nhân được che trên vận đơn; các thao tác quan trọng được ghi nhật ký.
>
> **Giới hạn:** tem chứng minh kiện đúng đơn và đúng Shop, không chứng minh hàng bên trong còn nguyên. Thanh toán và vận chuyển được giả lập.

---

Xem [hướng dẫn triển khai lên Render, Railway, Fly.io hoặc VPS](docs/DEPLOY.md) để dùng website và ứng dụng Android qua HTTPS.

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
    Buyer->>Platform: Kiểm tra tem trước khi nhận/trả COD (không đổi trạng thái, không chuyển tiền)
    Buyer->>Platform: [Handshake 2] Quét tem nhận kiện -> DELIVERED_VERIFIED, sàn vẫn giữ tiền
    Buyer->>Buyer: Mở hộp, kiểm tra hàng trong thời gian kiểm tra (mặc định 3 ngày)
    alt Hàng đúng hoặc hết thời gian kiểm tra
        Platform->>Platform: Giải ngân Escrow: Trừ 5% phí sàn -> Nạp tiền vào ví Shop -> COMPLETED
    else Hàng có vấn đề
        Buyer->>Platform: Khiếu nại -> Đóng băng tiền -> Admin phân xử
    end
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

Sau khi chạy `seed_extra.py`, có thêm các tài khoản dùng cùng mật khẩu:

| Vai trò | Tài khoản |
| --- | --- |
| Người mua | `buyer2@customer.vn`, `buyer3@customer.vn`, `buyer4@customer.vn`, `buyer5@customer.vn`, `buyer6@customer.vn` |
| Tài xế | `shipper2@fastship.vn`, `shipper3@fastship.vn` |
| Cửa hàng | `shop9@langsonmart.vn` (Lạng Sơn), `shop10@thienanstore.vn` (Quảng Ngãi), `shop11@nhatrangshop.vn` (Khánh Hòa), `shop12@daklakmart.vn` (Đắk Lắk) |

### Danh mục 606 sản phẩm có ảnh lưu tại máy

- **Điện tử & Công nghệ** gồm tai nghe, điện thoại, ổ cứng và màn hình.
- **Thời trang nam & nữ** gồm áo, đầm, giày và túi.
- **Nhà cửa & Đời sống** gồm nội thất, đồ trang trí và dụng cụ nhà bếp.
- **Mỹ phẩm & Chăm sóc cá nhân** gồm đồ trang điểm, chăm sóc da, chăm sóc tóc và nước hoa.
- **Sách & Văn phòng phẩm** gồm sách thiếu nhi, tiểu thuyết, sách kỹ thuật và sách kỹ năng.
- **Bách hóa & Thực phẩm** gồm thực phẩm tươi, đồ khô, đồ ăn vặt và đồ uống.
- **Thể thao & Dã ngoại** gồm bóng, vợt và trang phục vận động.
- **Đồng hồ & Phụ kiện** gồm đồng hồ, kính và trang sức.

`data/catalog.json` là nguồn dữ liệu dùng khi nạp danh mục. Mỗi sản phẩm có tên riêng, mô tả được biên tập bằng tiếng Việt, giá demo tính theo VND và ảnh lưu tại `app/static/catalog/`. Tên sách giữ nguyên theo bản ghi của Open Library và ảnh bìa có thể thuộc những ấn bản khác nhau. Xem [nguồn ảnh và giấy phép](app/static/catalog/CREDITS.md).

`tools/fetch_catalog_sources.py` dành cho người phát triển và cần Internet để tải bản ghi vào `data/raw/` và ảnh vào `app/static/catalog/`. Các nguồn đã được tải sẵn. `tools/build_catalog.py` chạy ngoại tuyến và dùng phần biên tập trong `data/*.vi.txt` để dựng lại JSON và tệp ghi nguồn. Thêm `--prune` để xóa ảnh JPEG không dùng trong thư mục danh mục.

```powershell
.\venv\Scripts\python.exe tools\build_catalog.py --prune
```

---

## 4. HƯỚNG DẪN KHỞI CHẠY VÀ TRẢI NGHIỆM

### Bước 1: Khởi động Web Server
```powershell
.\venv\Scripts\python.exe run.py
```
Máy chủ khởi chạy tại:
- **Giao diện Web Portal**: [http://localhost:8000](http://localhost:8000)
- **Tài liệu Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)

### Bước 2: Nạp dữ liệu mẫu hoặc cập nhật danh mục

`seed_data.py` xóa và tạo lại các bảng. Chỉ chạy bước này trên cơ sở dữ liệu dành cho demo.

```powershell
.\venv\Scripts\python.exe seed_data.py
```

Bản seed cơ bản nạp 366 sản phẩm. Có thể nạp thêm 4 cửa hàng, 240 sản phẩm dành riêng cho các cửa hàng này và 40 đơn hàng mẫu.

```powershell
.\venv\Scripts\python.exe seed_extra.py
```

Trên cơ sở dữ liệu đã khởi tạo có tài khoản riêng, chạy trực tiếp `seed_extra.py`.
Script chỉ thêm sản phẩm có tên và ảnh chưa được dùng, đồng thời cập nhật tồn kho, số lượng đã bán và số dư ví theo các đơn mẫu.
Các lần chạy sau bỏ qua bước nạp nếu đã có `buyer2@customer.vn`.

#### Cập nhật danh mục trên cơ sở dữ liệu hiện có

Sao lưu cơ sở dữ liệu và dừng máy chủ trước khi chạy lệnh sau trên cơ sở dữ liệu đã khởi tạo. Lệnh dùng cùng cấu hình `DATABASE_URL` với ứng dụng.

```powershell
.\venv\Scripts\python.exe refresh_catalog.py
```

Lệnh giữ ID, cửa hàng và tồn kho của sản phẩm từng có đơn hàng, đánh giá hoặc câu hỏi, đồng thời thay thông tin hiển thị bằng mục tương ứng trong danh mục. Lệnh xóa các sản phẩm ngoài danh mục chưa có các liên kết này, rồi bổ sung các mục còn thiếu. Đơn hàng giữ đơn giá đã ghi lúc mua. Các lần chạy sau trên dữ liệu đã cập nhật sẽ báo 0 thay đổi.

Danh mục mẫu có hai cấp và một số sản phẩm có tồn kho theo phân loại. `seed_extra.py` và `refresh_catalog.py` bổ sung phân loại, mã giảm giá và nội dung hỏi đáp mẫu. Tài khoản demo mặc định tắt xác thực hai bước.

Mã mẫu `GIAM20K` giảm 20.000 ₫ cho đơn từ 150.000 ₫. Khi cập nhật dữ liệu mẫu, mã cũ đã được sử dụng vẫn giữ nguyên để bảo toàn lịch sử.

#### Mã giảm giá và ký quỹ

Người mua chọn tối đa một mã sàn cho giỏ hàng và một mã riêng cho từng gian hàng. Điều kiện của mã gian hàng dựa trên tiền hàng của gian hàng đó. Điều kiện của mã sàn dựa trên tiền hàng còn lại sau các mã gian hàng. Phần giảm của sàn được chia theo tỷ lệ tiền hàng còn lại của từng gian hàng và làm tròn đến đồng.

- Mã gian hàng do gian hàng chịu. Phí hoa hồng và tiền trả cho gian hàng dựa trên tiền hàng sau mã gian hàng cộng phí giao hàng.
- Mã sàn do sàn chịu. Người mua trả số tiền sau cả hai loại mã. Khi giải ngân, sàn bù phần giảm của mã sàn vào cơ sở tính tiền cho gian hàng.
- Mỗi mã gian hàng dùng một lượt cho đơn của gian hàng đó. Mã sàn dùng một lượt cho cả lần thanh toán. Hủy đơn trước khi giao cho tài xế hoặc khi chưa thu tiền COD sẽ trả lượt mã gian hàng. Lượt mã sàn được trả khi tất cả đơn thuộc lần thanh toán đó đã được hủy theo điều kiện này.

### Bước 3: Chạy bộ kiểm thử tự động
```powershell
.\venv\Scripts\python.exe -m pytest -q -p no:warnings
```
Bộ kiểm thử bao gồm luồng đầu cuối, xác thực tem, ký quỹ, cửa hàng, dữ liệu danh mục, OTP, phân loại, mã giảm giá và kiểm duyệt. `conftest.py` chạy kiểm thử trên cơ sở dữ liệu tạm.

Đo thời gian phản hồi khi máy chủ đang chạy:
```powershell
.\venv\Scripts\python.exe tests\perf_measure.py http://127.0.0.1:8000
```

### Ghi chú khi chạy
- **Ứng dụng Android Bình An Mart** dùng chung cho người mua, gian hàng và tài xế. Xem [hướng dẫn cài APK, kết nối máy chủ LAN và dùng tài khoản trình diễn](mobile/binh_an_mart/README.md).
- **Camera trên web:** trình duyệt chỉ cho dùng camera trên `localhost` hoặc HTTPS. Để thử trên điện thoại, cần một đường dẫn HTTPS (ví dụ ngrok hoặc Cloudflare Tunnel). Không có camera thì dùng nút **Sao Chép Mã Token** ở vận đơn của Shop rồi dán vào ô nhập mã.
- **Trang web tài xế:** mở `/shipper` trên điện thoại qua HTTPS rồi chọn "Thêm vào màn hình chính" để cài dạng PWA.
- **Quên mật khẩu:** chưa gửi email thật, token được ghi vào log của máy chủ.
- **Khóa bí mật:** lần chạy đầu tự sinh tệp `.secret_key` (không đưa lên Git); có thể đặt qua biến môi trường `SECRET_KEY`.
- **Thời gian kiểm tra hàng:** mặc định 3 ngày, đổi bằng biến môi trường `INSPECTION_DAYS`. Máy chủ tự giải ngân các đơn hết hạn mỗi 10 phút; Admin có thể chạy ngay qua `POST /api/admin/release-due-escrows`.
- **Cơ sở dữ liệu:** `ecommerce_escrow.db` không còn được đưa lên Git (chứa hash mật khẩu và khóa của Shop). Chạy `seed_data.py` để tạo lại.
- **Sơ đồ UML:** chạy `report_assets/make_diagrams.py` để vẽ lại.
