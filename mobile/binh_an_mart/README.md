# Bình An Mart cho Android

Ứng dụng Bình An Mart dùng chung cho người mua, gian hàng và tài xế. Khách có thể duyệt sản phẩm sau khi lưu địa chỉ máy chủ. Sau khi đăng nhập, ứng dụng mở màn hình theo vai trò của tài khoản.

## Cài đặt và kết nối

- Android 7.0 (API 24) trở lên. Ưu tiên `mobile/dist/BinhAnMart-arm64.apk` cho điện thoại arm64. Dùng `mobile/dist/BinhAnMart.apk` nếu chưa biết loại CPU.
- Chép APK sang điện thoại và mở tệp. Nếu Android hỏi quyền cài ứng dụng từ nguồn này, cấp quyền cho ứng dụng đang mở tệp rồi tiếp tục cài đặt.
- Lần đầu mở **Bình An Mart**, ô địa chỉ đã điền sẵn `https://binh-an-mart.onrender.com`. Bấm **Kiểm tra kết nối**, rồi **Lưu địa chỉ**. Trong **Cài đặt máy chủ**, bấm **Dùng máy chủ mặc định** để điền lại địa chỉ này.
- Máy chủ Render có thể ngủ sau khoảng 15 phút không hoạt động. Khi thấy **Máy chủ đang khởi động, có thể mất tới 1 phút…**, hãy đợi ứng dụng phản hồi. Yêu cầu HTTPS chờ phản hồi lần đầu tối đa 70 giây. Yêu cầu GET tự thử lại một lần nếu hết thời gian chờ.
- Trang chủ mở cho khách. Để đăng nhập, vào **Tôi → Đăng nhập**. Cho phép dùng camera khi cần quét tem hoặc chụp ảnh. Có thể nhập hoặc dán mã tem thủ công.

## Trình diễn với máy chủ trên mạng LAN

1. Kết nối điện thoại và máy chạy FastAPI vào cùng mạng Wi-Fi.
2. Từ thư mục gốc của repo, chạy lệnh sau trong PowerShell.

   ```powershell
   .\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

3. Chạy `ipconfig` và tìm địa chỉ IPv4 của bộ điều hợp Wi-Fi. Nếu máy có IP `192.168.1.10`, địa chỉ máy chủ trong ứng dụng là `http://192.168.1.10:8000`.
4. Nếu Windows Firewall chặn kết nối, quản trị viên có thể mở PowerShell với quyền quản trị và cho phép TCP 8000 từ mạng con cục bộ trên hồ sơ Riêng tư.

   ```powershell
   New-NetFirewallRule -DisplayName "Binh An Mart LAN TCP 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private -RemoteAddress LocalSubnet
   ```

5. Trên điện thoại, có thể mở `http://<IP-LAN>:8000/health` bằng trình duyệt để chẩn đoán kết nối. Máy chủ hoạt động sẽ trả về `{"status":"healthy", ...}`. Nếu máy chủ đổi IP, cập nhật địa chỉ trong ứng dụng.

Ứng dụng hỗ trợ HTTP để trình diễn trên mạng LAN tin cậy. Nhập địa chỉ LAN trong **Cài đặt máy chủ**, bấm **Kiểm tra kết nối** rồi **Lưu địa chỉ**.

## Tài khoản trình diễn

Mật khẩu chung là `Password123!`. Máy chủ cần có dữ liệu trình diễn và các tài khoản tương ứng.

| Vai trò | Email |
| --- | --- |
| Người mua | `buyer@customer.vn`, `buyer2@customer.vn`, `buyer3@customer.vn`, `buyer4@customer.vn`, `buyer5@customer.vn`, `buyer6@customer.vn` |
| Gian hàng | `shop1@techstore.vn` |
| Tài xế | `shipper@fastship.vn` |

1. Người mua tìm một sản phẩm của TechStore, thêm vào giỏ và đặt hàng.
2. Gian hàng mở **Đơn hàng**, bấm **Đóng gói & xuất QR**, rồi mở vận đơn. Có thể hiển thị tem trên thiết bị thứ hai hoặc sao chép mã.
3. Tài xế mở **Giao hàng**, quét tem để lấy kiện, xem số tiền thu hộ và mở chỉ đường.
4. Người mua vào **Đơn mua → Đang giao → Quét tem nhận hàng**, xem gian hàng, sản phẩm và số tiền thu hộ rồi xác nhận nhận kiện.
5. Khi kiểm tra xong, người mua bấm **Đã nhận đúng hàng** để hoàn tất đơn. Trong thời hạn kiểm tra, có thể gửi khiếu nại kèm ảnh.

VNPAY và MoMo sử dụng mã QR mô phỏng. Ví của sàn và COD đặt đơn trực tiếp như trên web. Dịch vụ báo giá và sắp xếp **Gần tôi** sử dụng tọa độ mẫu Hà Nội của luồng web. **Thông báo** ghi nhận trạng thái đơn khi ứng dụng tải lại danh sách đơn.

## Tự kiểm tra và tạo APK

Dùng Flutter 3.47.9 (Dart 3.13.7), JDK 17, Android SDK Platform 36, Build-Tools 36.0.0 và NDK 28.2.13676358. Các lệnh sau chạy trong `mobile/binh_an_mart` trên PowerShell.

```powershell
flutter pub get
flutter analyze
flutter test
flutter build apk --release
New-Item -ItemType Directory -Force ..\dist
Copy-Item .\build\app\outputs\flutter-apk\app-release.apk ..\dist\BinhAnMart.apk
flutter build apk --release --split-per-abi
Copy-Item .\build\app\outputs\flutter-apk\app-arm64-v8a-release.apk ..\dist\BinhAnMart-arm64.apk
```

Hai tệp phát hành sử dụng chữ ký gỡ lỗi để cài thử. Thư mục `mobile/dist/` được Git bỏ qua.

