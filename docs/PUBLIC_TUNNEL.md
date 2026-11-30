# Mở Bình An Mart qua Cloudflare Quick Tunnel

Quick Tunnel chuyển tiếp một địa chỉ HTTPS dạng `https://<tên-ngẫu-nhiên>.trycloudflare.com` đến FastAPI trên laptop tại `http://127.0.0.1:8000`. Trình duyệt và ứng dụng điện thoại có thể dùng cùng địa chỉ đó từ mạng khác. Dịch vụ miễn phí và chạy mà không cần tài khoản Cloudflare hay tên miền riêng.

- Địa chỉ HTTPS thay đổi mỗi lần mở tunnel. Khi dừng tunnel, địa chỉ của lần chạy đó hết hiệu lực.
- Laptop phải bật, có mạng, không ở chế độ ngủ và giữ cửa sổ chạy tunnel mở. Quick Tunnel không có cam kết thời gian hoạt động, giới hạn 200 yêu cầu đang xử lý đồng thời và không hỗ trợ Server-Sent Events (SSE). [Tài liệu Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- Ai có địa chỉ đều có thể truy cập bản demo. Các tài khoản demo vẫn dùng `Password123!`, riêng `admin@ecommerce.vn` dùng mật khẩu ngẫu nhiên đã lưu trong `.env`.

## Khởi động và dừng

1. Trên Windows, mở thư mục dự án và nhấp đúp `run_public.bat`. Nếu đang dùng PowerShell, có thể chạy `.\venv\Scripts\python.exe -B .\run_public.py` từ thư mục gốc dự án.
2. Đợi dòng kiểm tra `/health` qua HTTPS báo **hoạt động**. Mở địa chỉ in trong cửa sổ, quét mã QR bằng camera điện thoại, hoặc sao chép địa chỉ từ `public_url.txt`.
3. Nhấn **Ctrl+C** trong cửa sổ đó để dừng tunnel. Nếu script đã tự khởi động FastAPI thì nó cũng dừng FastAPI. Máy chủ FastAPI đã chạy từ trước vẫn tiếp tục phục vụ trên cổng 8000.

Nếu chưa cài `cloudflared`, chạy lệnh sau trong PowerShell rồi mở lại cửa sổ terminal nếu cần.

```powershell
winget install --id Cloudflare.cloudflared -e --accept-source-agreements --accept-package-agreements
```

Nếu nhật ký báo `429 Tunnelstore request failed` khi mở tunnel, Cloudflare chưa cấp địa chỉ. Chờ một lúc rồi chạy lại `run_public.bat`.

## Kết nối ứng dụng trên điện thoại

1. Mở ứng dụng Bình An Mart và vào màn hình nhập địa chỉ máy chủ.
2. Dán địa chỉ của lần chạy hiện tại, gồm cả `https://`. Chỉ nhập địa chỉ gốc, ví dụ `https://ten-ngau-nhien.trycloudflare.com`.
3. Lưu địa chỉ rồi kết nối. Sau mỗi lần mở lại tunnel, nhập địa chỉ mới vào màn hình này.

## Mật khẩu quản trị

Mở tệp `.env` ở thư mục gốc dự án và lấy giá trị `ADMIN_DEMO_PASSWORD` để đăng nhập bằng `admin@ecommerce.vn`. Giữ tệp này riêng tư. Nếu cần đổi lại mật khẩu, chạy `.\venv\Scripts\python.exe -B .\set_admin_password.py`. Script lưu bản sao cơ sở dữ liệu SQLite trước khi cập nhật mật khẩu và thu hồi các phiên quản trị cũ.

## Dùng tên miền cố định sau này

1. Tạo tài khoản Cloudflare và thêm tên miền bạn sở hữu vào Cloudflare. Hoàn tất thiết lập DNS cho tên miền.
2. Trong bảng điều khiển Cloudflare, vào **Networking → Tunnels → Create Tunnel**, đặt tên cho tunnel và chọn Windows.
3. Chạy lệnh **Install and Run** mà Cloudflare cung cấp trên laptop để kết nối `cloudflared` với tunnel đã đặt tên. Giữ bí mật token trong lệnh.
4. Trong **Routes**, thêm tuyến **Published application**. Chọn tên miền phụ, ví dụ `mart.example.com`, và đặt **Service URL** thành `http://127.0.0.1:8000`.
5. Duy trì FastAPI trên cổng 8000 và kiểm tra `https://mart.example.com/health`. Sau đó nhập địa chỉ HTTPS cố định này vào ứng dụng điện thoại. [Hướng dẫn thiết lập Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/get-started/)
