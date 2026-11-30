# Triển khai Bình An Mart lên máy chủ

Một container FastAPI phục vụ cả website và API Android. Khi đã có URL HTTPS công khai, điện thoại có thể kết nối qua Wi-Fi hoặc dữ liệu di động, kể cả khi laptop đã tắt.

## Cấu hình chung

Giữ **một instance và một tiến trình Uvicorn** cho SQLite. Dùng Dockerfile ở thư mục gốc, để HTTPS kết thúc ở proxy của nhà cung cấp hoặc proxy trên VPS. Chỉ cho proxy truy cập cổng Uvicorn vì lệnh khởi động tin cậy các header do proxy gửi.

Khi triển khai từ GitHub, chọn nhánh chứa cấu hình triển khai, các script seed, `data/catalog.json` và ảnh trong `app/static/catalog/`.

| Biến | Giá trị và cách dùng |
| --- | --- |
| `APP_ENV` | Đặt `production` để bật khởi tạo dữ liệu mẫu khi cơ sở dữ liệu chưa có người dùng và yêu cầu khóa ký JWT. |
| `PORT` | Mặc định `8000`. Giữ giá trị do Render hoặc Railway cấp tự động. Cổng trên Fly phải khớp `internal_port` trong `fly.toml`. |
| `DATABASE_URL` | `sqlite:////data/ecommerce_escrow.db` với volume tại `/data`. Mặc định khi chạy local là `sqlite:///./ecommerce_escrow.db`. |
| `UPLOAD_DIR` | Đặt `/data/uploads` để giữ ảnh người dùng tải lên. Ứng dụng vẫn phục vụ ảnh qua `/static/uploads/`. |
| `SECRET_KEY` | Bí mật bắt buộc. Giữ cùng một giá trị qua các lần triển khai. Đổi khóa sẽ làm JWT cũ hết hiệu lực. |
| `ADMIN_DEMO_PASSWORD` | Bí mật dùng khi nạp dữ liệu lần đầu cho `admin@ecommerce.vn`. Chọn mật khẩu ngẫu nhiên, tối đa 72 byte UTF-8. Nếu bỏ trống, ứng dụng đặt một mật khẩu ngẫu nhiên và chỉ lưu bản băm. Có thể đặt mật khẩu sau qua terminal của máy chủ. |
| `CORS_ORIGINS` | Để trống nếu dùng website đi kèm và Android. Nếu có frontend trình duyệt khác origin, nhập các origin HTTPS cách nhau bằng dấu phẩy, ví dụ `https://web.example.com,https://admin.example.com`. |
| `INSPECTION_DAYS` | Số ngày người mua được kiểm tra hàng trước khi hết hạn khiếu nại, mặc định `3`. |

Tạo khóa JWT bằng trình quản lý mật khẩu hoặc lệnh `python -c "import secrets; print(secrets.token_urlsafe(48))"` trên máy của bạn. Lưu khóa và mật khẩu quản trị riêng trong phần bí mật của nhà cung cấp. Bản triển khai vẫn chứa tài khoản, đơn hàng và thanh toán mẫu. Chỉ dùng dữ liệu thử nghiệm khi chia sẻ bản demo.

## Render

1. Tạo tài khoản Render, kết nối GitHub và cấp quyền đọc repo cho Render.
2. Chọn **New → Blueprint**, chọn repo và nhánh chứa `render.yaml` ở thư mục gốc. Blueprint dùng Dockerfile, gói `0.5c-512mb`, một instance, đĩa 1 GB gắn tại `/data` và health check `/health`.
3. Điền `ADMIN_DEMO_PASSWORD` khi Render hỏi. Render tự sinh `SECRET_KEY`. Có thể bổ sung `CORS_ORIGINS` và `INSPECTION_DAYS` trong **Environment** của service.
4. Áp dụng Blueprint. Mở **Logs** để theo dõi lần nạp dữ liệu, kiểm tra **Disks** để xác nhận mount path `/data`, rồi lấy URL `https://<tên-service>.onrender.com` trên trang service.
5. Nếu chỉ cần demo miễn phí, tạo **Web Service** từ repo với runtime **Docker**, chọn **Free**, đặt health check `/health` và nhập biến môi trường thủ công. Giữ hai đường dẫn `/data` trong bảng để dùng thư mục tạm có sẵn trong image. Free ngủ sau 15 phút không có lưu lượng và không hỗ trợ đĩa bền vững. Gói trả phí trong Blueprint khoảng **7 USD/tháng** cộng **0,25 USD/GB/tháng** cho đĩa. Giá và giới hạn có thể thay đổi. [Render Docker Hosting](https://render.com/hosting/docker), [bảng giá Render](https://render.com/pricing), [đĩa bền vững](https://render.com/docs/disks).

## Railway

1. Tạo tài khoản Railway, kết nối GitHub rồi chọn **New Project → Deploy from GitHub repo**. Chọn repo và nhánh cần triển khai. Railway dùng Dockerfile ở thư mục gốc. Giữ lệnh khởi động mặc định của image.
2. Trong project canvas, tạo **Volume** cho service, nhập mount path `/data` và xác nhận volume gắn đúng service. Giữ một replica.
3. Trong **Variables**, đặt `APP_ENV`, `DATABASE_URL`, `UPLOAD_DIR`, `SECRET_KEY`, `ADMIN_DEMO_PASSWORD` theo bảng trên và thêm `RAILWAY_RUN_UID=0`. Railway gắn volume với chủ sở hữu root. Entry point đổi chủ thư mục mount rồi chạy Uvicorn bằng UID/GID `10001`.
4. Trong **Settings**, đặt **Healthcheck Path** là `/health`. Mở **Networking → Public Networking → Generate Domain**. Nếu được hỏi cổng đích, dùng đúng giá trị `PORT` của service. Áp dụng các thay đổi, xem **Deploy Logs** và lấy URL `https://<tên-service>.up.railway.app`.
5. Railway công bố giới hạn volume **0,5 GB** cho Free và Trial, **5 GB** cho Hobby. Hobby có phí **5 USD/tháng**, gồm 5 USD tín dụng sử dụng tài nguyên. Chi phí và giới hạn có thể thay đổi. [Volume Railway](https://docs.railway.com/volumes), [gói Railway](https://docs.railway.com/pricing/plans).

## Fly.io

1. Tạo tài khoản Fly.io, cài `flyctl`, đăng nhập bằng `fly auth login` và mở terminal tại thư mục gốc của repo.
2. Thay `binh-an-mart-thay-ten` trong `fly.toml` bằng tên ứng dụng chưa được sử dụng. Tạo app và volume 1 GB trong cùng vùng `sin`. Nếu chọn vùng khác, sửa cả `primary_region` và tham số `--region`.

   ```sh
   fly apps create <ten-app>
   fly volumes create binh_an_data --region sin --size 1
   ```

3. Chạy `fly secrets import --stage`, nhập hai dòng `SECRET_KEY=<khóa-ngẫu-nhiên>` và `ADMIN_DEMO_PASSWORD=<mật-khẩu>` qua đầu vào của lệnh, rồi kết thúc đầu vào bằng Ctrl+D trên macOS/Linux hoặc Ctrl+Z rồi Enter trên Windows. `fly.toml` đã khai báo các biến còn lại. [Fly Secrets](https://fly.io/docs/flyctl/secrets-import/).
4. Chạy `fly deploy --ha=false` để build từ Dockerfile và tạo một Machine. Nếu đã có image trong registry mà Fly đọc được, dùng `fly deploy --ha=false --image <image:tag>`. Dùng `fly status`, `fly volumes list` và `fly logs` để kiểm tra Machine, volume và lần nạp dữ liệu. URL mặc định là `https://<tên-app>.fly.dev`.
5. Machine trong mẫu chạy liên tục để xử lý các đơn đến hạn giải ngân. Fly tính phí Machine theo vùng và cấu hình. Volume tính **0,15 USD/GB/tháng**, cộng phí snapshot và lưu lượng nếu phát sinh. Giá và giới hạn có thể thay đổi. [Fly Volumes](https://fly.io/docs/launch/volume-storage/), [bảng giá Fly.io](https://fly.io/docs/about/pricing/).

## VPS với Docker và Caddy

1. Tạo tài khoản tại nhà cung cấp VPS, tạo máy Linux có IP công khai, rồi cài Docker và Caddy. Trỏ bản ghi DNS của tên miền về IP máy chủ. Cho phép cổng TCP 80 và 443 qua tường lửa.
2. Clone repo vào VPS hoặc gửi bản mã nguồn lên VPS, rồi chạy `docker build -t binh-an-mart .` tại thư mục gốc. Nếu dùng registry, chạy `docker pull <image:tag>` và thay tên image trong lệnh bên dưới.
3. Tạo file `/etc/binh-an-mart.env` trên VPS, đặt quyền đọc/ghi cho chủ sở hữu bằng `chmod 600` và điền cấu hình dưới đây với bí mật thật. Giữ file ở ngoài repo.

   ```dotenv
   APP_ENV=production
   PORT=8000
   DATABASE_URL=sqlite:////data/ecommerce_escrow.db
   UPLOAD_DIR=/data/uploads
   SECRET_KEY=<khóa-ngẫu-nhiên>
   ADMIN_DEMO_PASSWORD=<mật-khẩu>
   ```

4. Tạo volume và chạy container. Cổng backend chỉ mở trên loopback của VPS để Caddy chuyển tiếp.

   ```sh
   docker volume create binh-an-data
   docker run -d --name binh-an-mart --restart unless-stopped \
     --env-file /etc/binh-an-mart.env \
     --mount source=binh-an-data,target=/data \
     -p 127.0.0.1:8000:8000 binh-an-mart
   docker logs binh-an-mart
   ```

5. Thêm cấu hình sau vào `/etc/caddy/Caddyfile` và nạp lại Caddy bằng `sudo systemctl reload caddy`. Caddy cấp chứng chỉ và chuyển hướng HTTP sang HTTPS khi DNS đã trỏ đúng và cổng đã mở.

   ```caddy
   mart.example.com {
       reverse_proxy 127.0.0.1:8000
   }
   ```

6. Khi cập nhật, build hoặc pull image mới rồi tạo lại container với cùng volume và file cấu hình. VPS cơ bản có giá tham khảo từ **4 USD/tháng** tại DigitalOcean. Tên miền, sao lưu và lưu lượng vượt gói có thể tính thêm. Giá và giới hạn có thể thay đổi. [Caddy Automatic HTTPS](https://caddyserver.com/docs/automatic-https), [giá VPS tham khảo](https://www.digitalocean.com/products/droplets).

## Lần khởi động đầu và kết nối điện thoại

1. Khi SQLite chưa có người dùng, FastAPI chạy `seed()`, `seed_extra()` rồi đặt mật khẩu quản trị trước khi nhận yêu cầu. Nhật ký sẽ có dòng `Demo seed completed`. Nếu cơ sở dữ liệu đã có người dùng, ứng dụng ghi `Skipping demo seed`.
2. Từ trình duyệt mở `https://<tên-miền>/health` và xác nhận `"status":"healthy"`. Mở trang chủ, thử một ảnh sản phẩm và đăng nhập. Trang quản trị ở `/admin/login`.
3. Trên Android, mở **Bình An Mart → Cài đặt máy chủ**. Ô **Địa chỉ máy chủ** nhận URL gốc, ví dụ `https://mart.example.com`. Bấm **Kiểm tra kết nối**, rồi **Lưu địa chỉ**. Duyệt danh mục hoặc đăng nhập bằng tài khoản của máy chủ đó.

## Dữ liệu qua các lần triển khai

- Khi giữ volume `/data`, SQLite giữ tài khoản, sản phẩm, đơn hàng, giao dịch và lịch sử. `/data/uploads` giữ ảnh đã tải lên. Ảnh danh mục mẫu đi kèm image và được cung cấp lại từ cùng đường dẫn khi cập nhật.
- Ở gói miễn phí hoặc cấu hình dùng ổ tạm, lần khởi động lại hoặc triển khai lại có thể thay hệ thống tệp của container. Khi đó, SQLite và ảnh tải lên bị mất. Ứng dụng sẽ nạp lại dữ liệu mẫu trên cơ sở dữ liệu mới. Giữ volume qua các lần thay container và sao lưu SQLite cùng thư mục ảnh sang nơi khác nếu cần phục hồi.
- Biến bí mật nằm trong cấu hình của nhà cung cấp. Nếu chỉ đổi tên miền hoặc nhà cung cấp, cập nhật URL trong ứng dụng Android. Khi chuyển dữ liệu, khôi phục bản sao SQLite và thư mục ảnh vào volume mới trước lần khởi động đầu tiên. Trên VPS, bảo đảm UID/GID `10001` có quyền ghi vào dữ liệu đã khôi phục.

## Đổi mật khẩu quản trị

Với cơ sở dữ liệu đã có người dùng, dùng terminal của service đang chạy để đổi mật khẩu. Trên Render, mở **Shell**. Trên Railway, kết nối bằng `railway ssh`. Trên Fly, dùng `fly ssh console --user binhan`. Trong terminal từ xa, chạy lệnh sau để nhập mật khẩu mới hai lần. Chương trình cập nhật bản băm và thu hồi phiên cũ.

```sh
cd /srv/binh-an
python set_admin_password.py --prompt
```

Trên VPS, dùng `docker exec -it --user 10001:10001 binh-an-mart python set_admin_password.py --prompt`. Sau khi đổi, cập nhật bí mật `ADMIN_DEMO_PASSWORD` nếu muốn một cơ sở dữ liệu mới dùng cùng mật khẩu. Biến này chỉ được đọc để đặt mật khẩu trong lần nạp dữ liệu đầu tiên.
