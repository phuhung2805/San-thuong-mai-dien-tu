# Ôn tập vấn đáp Bình An Mart

**Tiểu luận môn Công nghệ phần mềm**

Nguyễn Phú Hưng · Lớp K59KMT.K01 · GV hướng dẫn ThS. Nguyễn Thị Hương

Trường Đại học Kỹ thuật Công nghiệp – Đại học Thái Nguyên

Khi ôn, hãy tập trả lời thành tiếng rồi mở đúng hàm. Với mỗi thao tác, hãy chỉ ra ba điều: ai được làm, trạng thái nào thay đổi và tiền có dịch chuyển hay chưa.

## Giới thiệu đề tài trong 2 phút

Em chào cô. Em là Nguyễn Phú Hưng, lớp K59KMT.K01. Đề tài của em là Bình An Mart, một sàn thương mại điện tử đa gian hàng có mô phỏng ký quỹ và xác thực kiện hàng bằng tem QR. Em chọn bài toán này vì khi nhận hàng, người mua có thể gặp kiện mạo danh để thu tiền hộ, hoặc chỉ phát hiện hàng bị tráo sau khi mở hộp. Vận đơn in ra còn có nguy cơ làm lộ số điện thoại và địa chỉ.

Giải pháp của em gắn việc giao kiện với việc trả tiền cho gian hàng. Khi đặt hàng trả trước, sàn ghi nhận khoản ký quỹ. Khi shop đóng gói, máy chủ tạo một tem QR chứa mã xác thực HMAC-SHA256. Tài xế quét tem ở kho để nhận kiện. Khách kiểm tra tem để đối chiếu đúng đơn, đúng shop và số tiền thu hộ. Sau khi khách xác nhận nhận kiện, sàn vẫn giữ tiền trong ba ngày để khách mở hộp kiểm tra. Khách có thể xác nhận sớm để shop nhận tiền, hoặc gửi khiếu nại để quản trị viên xử lý.

Bản mẫu có website, API FastAPI và ứng dụng Android Flutter dùng chung cho người mua, gian hàng và tài xế. Quản trị viên dùng web. Em có thể trình diễn một đơn hàng từ lúc đặt đến lúc ví shop tăng, và cho thấy hệ thống từ chối một mã tem sai. Báo cáo ghi nhận 108 ca kiểm thử backend đạt với độ phủ 91%, và kiểm thử hệ thống 10 phân hệ đạt 154/154 tình huống. Giới hạn chính là tem chỉ xác thực mã trên kiện, còn nội dung trong hộp phải được người mua kiểm tra. Thanh toán và vận chuyển đều được mô phỏng.

## Sơ đồ nhanh luồng nghiệp vụ

- **Đặt hàng** → nhóm món theo shop, chụp lại đơn giá, trừ tồn kho. Trả trước giả lập → đơn `PAID_ESCROW`, ký quỹ `HELD`. COD → đơn `PENDING`, ký quỹ `AWAITING_COD`.
- **Làm sao tránh tạo 2 đơn khi bấm 2 lần?** Khi bắt đầu xử lý, ứng dụng đặt cờ đang gửi và vô hiệu hóa nút “Đặt hàng”. Nếu người mua bấm lần nữa trong lúc chờ, ứng dụng bỏ qua thao tác đó và chỉ gửi một yêu cầu tạo đơn.
- **Shop đóng gói và in tem QR** → đơn `PACKED`, kiện `CREATED`. **Tài xế quét lấy hàng** → kiện `PICKED_UP`, đơn `IN_TRANSIT`, gán tài xế.
- **Khách kiểm tra tem** → xem đơn, shop, món và số tiền thu hộ. Bước này giữ nguyên trạng thái đơn và tiền. **Khách xác nhận nhận kiện** → kiện `DELIVERED`, đơn `DELIVERED_VERIFIED`, COD chuyển `AWAITING_COD` → `HELD`, bắt đầu hạn kiểm tra.
- **Kiểm tra hàng trong 3 ngày mặc định** → khách bấm **Đã nhận đúng hàng** hoặc máy chủ xử lý khi đến hạn → ký quỹ `RELEASED`, đơn `COMPLETED`, cộng tiền ròng vào ví shop sau khi trừ phí.
- **Khiếu nại** → từ `IN_TRANSIT`, `DELIVERY_FAILED` hoặc `DELIVERED_VERIFIED`, đơn sang `DISPUTED`. Tiền `HELD` bị đóng băng, COD chưa thu vẫn chờ thu. Admin có thể cho hoàn tiền, gắn cờ gian lận hoặc xử lý có lợi cho shop. Nếu khách chưa nhận kiện, phán quyết có lợi cho shop đưa đơn trở lại trạng thái trước khi khiếu nại.
- **Giao thất bại hoặc giao lại** → tài xế đang giữ kiện báo lý do, đơn và kiện sang `DELIVERY_FAILED`. Cùng tài xế bấm giao lại, đơn về `IN_TRANSIT`, kiện về `PICKED_UP`.
- **Hủy đơn** → nhánh thường dùng trước khi lấy kho, chuyển đơn sang `CANCELLED`, trả tồn kho và đánh dấu hoàn ký quỹ. COD chưa thu có số tiền hoàn bằng 0. Hàm hủy hiện cũng cho qua trạng thái `DELIVERY_FAILED`, vì vậy khi mô tả ràng buộc hãy phân biệt luồng thông thường với điều kiện thực tế trong code.

## Các file cần nắm

1. `app/main.py:lifespan` — gắn các router, khởi tạo bản demo production và chạy vòng tự giải ngân.
2. `app/models.py:Order` — bảng đơn hàng và quan hệ với các dòng hàng, kiện, ký quỹ.
3. `app/config.py:Settings` — mặc định ngày kiểm tra, phí sàn, tuổi tem và giới hạn ảnh.
4. `app/security.py:generate_package_token` — tạo dữ liệu tem, HMAC và ảnh QR.
5. `app/modules/auth/dependencies.py:get_current_user` — nhận JWT, đọc người dùng và kiểm tra phiên.
6. `app/modules/auth/router.py:login_user` — đăng nhập, bcrypt và giới hạn thử sai.
7. `app/modules/order/service.py:process_checkout` — tách đơn theo shop, trừ tồn kho và tạo ký quỹ.
8. `app/modules/shop/service.py:pack_order_and_generate_qr` — kiểm tra đơn thuộc shop, đóng gói và cấp tem.
9. `app/modules/shipper/service.py:process_shipper_pickup` — quét ở kho và gán tài xế.
10. `app/modules/buyer/service.py:process_buyer_verification` — nhận kiện và đặt hạn kiểm tra.
11. `app/modules/escrow/service.py:credit_shop_payout` — cập nhật có điều kiện trước khi cộng tiền ví.
12. `app/modules/dispute/service.py:resolve_dispute` — phân xử theo việc khách đã nhận kiện hay chưa.
13. `app/modules/discovery/router.py:generate_privacy_waybill` — quyền xem vận đơn, dữ liệu đã che và tem.
14. `mobile/binh_an_mart/lib/ui/buyer_orders.dart:_receive` — các bước kiểm tra và nhận kiện trên điện thoại.
15. `test_system_flow.py:test_full_e2e_security_and_escrow_flow` — ca chạy xuyên suốt qua bốn vai trò.

## Câu hỏi vấn đáp

### A Tổng quan và lý do chọn đề tài

**01. Câu hỏi — Vì sao em chọn Bình An Mart?**

**Trả lời gợi ý.** Em chọn khâu giao nhận vì người mua khó biết ai thực sự gửi kiện và có thể bị yêu cầu trả COD cho kiện mạo danh. Em cũng muốn minh họa cách sàn xử lý khi khách mở hộp phát hiện hàng có vấn đề. Vì vậy em kết hợp kiểm tra tem trước khi nhận với giữ tiền thêm một thời gian sau khi nhận.

**Mở code ở đâu.** `app/modules/buyer/service.py:check_buyer_package` và `app/modules/buyer/service.py:process_buyer_verification`.

**02. Câu hỏi — Sản phẩm em đã xây dựng gồm những gì?**

**Trả lời gợi ý.** Em có website bán hàng, giao diện riêng cho shop, tài xế và quản trị, cùng ứng dụng Android ba vai trò. Người mua có thể tìm hàng và đặt đơn, shop đóng gói, tài xế lấy kiện và người mua xác thực khi nhận. Phần ký quỹ, khiếu nại và nhật ký minh họa cách sàn theo dõi giao dịch. Tiền, giao nhận và dữ liệu trình diễn đều nằm trong phạm vi của một sản phẩm mẫu môn học.

**Mở code ở đâu.** `app/main.py:serve_shop_dashboard` và `mobile/binh_an_mart/lib/main.dart:main`.

**03. Câu hỏi — Người mua, shop, tài xế và admin làm gì?**

**Trả lời gợi ý.** Người mua đặt đơn, nhận kiện, xác nhận hoặc khiếu nại. Shop quản lý sản phẩm, đóng gói và xem ví. Tài xế lấy kiện, giao hàng và báo thất bại hoặc giao lại. Admin xem chỉ số, nhật ký và phân xử.

**Mở code ở đâu.** `app/models.py:UserRole` và `app/modules/admin/router.py:get_audit_trail`.

### B Quy trình công nghệ phần mềm

**04. Câu hỏi — Yêu cầu chức năng và phi chức năng khác nhau thế nào?**

**Trả lời gợi ý.** Yêu cầu chức năng mô tả việc hệ thống phải làm, ví dụ đặt đơn hoặc xác thực tem. Yêu cầu phi chức năng mô tả mức chất lượng hay ràng buộc khi làm việc đó, ví dụ người ngoài đơn bị chặn và thao tác có thời gian phản hồi mục tiêu. Em kiểm chứng từng loại bằng kết quả API, ca kiểm thử và phép đo phù hợp.

**Mở code ở đâu.** `app/modules/order/router.py:checkout_cart` và `tests/perf_measure.py:timed`. Xem thêm báo cáo v4 mục 3.1.

**05. Câu hỏi — Khi đặc tả use case “Nhận kiện”, em viết gì?**

**Trả lời gợi ý.** Tác nhân là người mua và tiền điều kiện là đăng nhập bằng tài khoản sở hữu đơn. Luồng chính là mở đơn đang giao, kiểm tra tem, đối chiếu thông tin rồi xác nhận nhận kiện. Hậu điều kiện là kiện đã giao và sàn còn giữ tiền. Nhánh lỗi có thể là tem sai hoặc kiện chưa được lấy kho.

**Mở code ở đâu.** `report_assets/make_diagrams.py:use_case` và `app/modules/buyer/service.py:process_buyer_verification`.

**06. Câu hỏi — Em đọc ERD qua một đơn cụ thể thế nào?**

**Trả lời gợi ý.** Em bắt đầu ở đơn có mã người mua và mã shop. Từ đơn xem các dòng sản phẩm, kiện hàng, khoản ký quỹ và lịch sử trạng thái. Khóa ngoại nối các bảng, còn đơn giá được lưu trong dòng hàng để đơn cũ giữ giá tại thời điểm mua. ERD giúp em biết cần đọc bảng nào khi kiểm tra một giao dịch.

**Mở code ở đâu.** `report_assets/make_diagrams.py:erd`, `app/models.py:Order` và `app/models.py:OrderItem`.

**07. Câu hỏi — Biểu đồ trạng thái cho biết điều gì?**

**Trả lời gợi ý.** Biểu đồ cho biết một đơn đang ở bước nào và sự kiện nào cho phép chuyển sang bước khác. Ví dụ quét lấy kiện đưa đơn từ đã đóng gói sang đang giao, còn nhận kiện đưa đơn sang đã xác thực giao. Đơn, kiện và ký quỹ có bộ trạng thái riêng nên em nói rõ đang chỉ vào đối tượng nào.

**Mở code ở đâu.** `report_assets/make_diagrams.py:state_machine` và `app/models.py:OrderStatus`.

**08. Câu hỏi — Biểu đồ tuần tự khác gì biểu đồ trạng thái trong luồng này?**

**Trả lời gợi ý.** Biểu đồ tuần tự cho thấy các bên gửi yêu cầu theo thứ tự nào. Shop gọi máy chủ để tạo tem, tài xế gửi tem khi lấy kiện, người mua gửi tem khi kiểm tra và nhận kiện. Biểu đồ trạng thái giúp em chỉ ra đơn được phép đổi sang trạng thái nào sau từng lời gọi đó.

**Mở code ở đâu.** `report_assets/make_diagrams.py:sequence` và `app/modules/shipper/router.py:shipper_handshake_pickup`.

**09. Câu hỏi — Em dùng mô hình phát triển nào và quản lý mã nguồn ra sao?**

**Trả lời gợi ý.** Báo cáo mô tả cách làm lặp và tăng dần, từ phân tích yêu cầu sang xây từng phần rồi kiểm thử và sửa. Lịch sử Git thể hiện các mốc từ hệ thống ban đầu đến sửa bảo mật, bổ sung thời hạn kiểm tra và ứng dụng Android. Em có thể dùng `git log --oneline` để xem mốc và `git show 58b297f` để mở một lần thay đổi có ca hồi quy.

**Mở code ở đâu.** `tests/test_security_regressions.py:test_forgot_password_response_does_not_contain_token`. Xem thêm báo cáo v4 mục 1.5.

### C Kiến trúc và công nghệ

**10. Câu hỏi — Một yêu cầu từ màn hình đi qua các tầng thế nào?**

**Trả lời gợi ý.** Web hoặc Flutter gửi HTTP tới FastAPI. Router nhận dữ liệu, dùng schema để kiểm tra cấu trúc và dùng dependency để lấy người dùng. Service thực hiện nghiệp vụ bằng phiên SQLAlchemy rồi ghi vào SQLite. Ví dụ nút đặt hàng gọi router checkout, router chuyển dữ liệu xuống service tách đơn.

**Mở code ở đâu.** `app/modules/order/router.py:checkout_cart`, `app/schemas.py:CheckoutRequest` và `app/modules/order/service.py:process_checkout`.

**11. Câu hỏi — FastAPI và Uvicorn có nhiệm vụ gì? REST API ở đây trông thế nào?**

**Trả lời gợi ý.** Uvicorn chạy ứng dụng FastAPI và nhận yêu cầu HTTP. FastAPI ánh xạ URL và phương thức HTTP vào hàm, kiểm tra dữ liệu đầu vào và sinh Swagger UI ở đường dẫn `/docs`. Ví dụ GET đọc chi tiết đơn, POST checkout tạo đơn và POST hủy thay đổi trạng thái. Web và điện thoại dùng chung các điểm cuối.

**Mở code ở đâu.** `run.py:10` và `app/modules/order/router.py:get_order_details`.

**12. Câu hỏi — SQLAlchemy làm gì, SQLite lưu gì?**

**Trả lời gợi ý.** SQLAlchemy là lớp ánh xạ đối tượng Python sang bảng và cung cấp phiên truy vấn. SQLite là cơ sở dữ liệu dạng tệp đang dùng để lưu tài khoản, catalog, đơn, ký quỹ và nhật ký. Service thêm hoặc cập nhật đối tượng rồi commit giao dịch. Khi trừ kho có xung đột, code có thể rollback để bỏ phần đơn đang ghi.

**Mở code ở đâu.** `app/database.py:get_db` và `app/modules/order/service.py:process_checkout`.

**13. Câu hỏi — Mười module được chia theo nguyên tắc nào?**

**Trả lời gợi ý.** Các router chia theo trách nhiệm nghiệp vụ. Nhóm tài khoản và thao tác theo vai trò gồm auth, shop, shipper, buyer. Nhóm xử lý luồng gồm order, escrow, discovery, dispute, review và admin. Nhiều module có router và service riêng, còn một số logic đơn giản nằm ngay trong router.

**Mở code ở đâu.** `app/main.py:121` và `app/modules/review/service.py:create_verified_review`.

**14. Câu hỏi — JWT và RBAC làm việc cùng nhau thế nào?**

**Trả lời gợi ý.** Khi đăng nhập, máy chủ cấp JWT ký HS256 chứa mã người dùng, vai trò, hạn và phiên bản phiên. API đọc Bearer hoặc cookie, kiểm chữ ký và hạn rồi tải người dùng từ cơ sở dữ liệu. Dependency phân quyền dùng vai trò hiện tại của người dùng. API nhạy cảm còn phải kiểm tra người đó có liên quan đến đơn cụ thể hay không.

**Mở code ở đâu.** `app/modules/auth/router.py:issue_session` và `app/modules/auth/dependencies.py:require_role`.

**Cô có thể hỏi tiếp.** Token tem khác JWT đăng nhập thế nào? Tem là mã của kiện, còn JWT xác thực phiên người dùng.

**15. Câu hỏi — Một ứng dụng Flutter có ba vai trò bằng cách nào?**

**Trả lời gợi ý.** App lưu URL máy chủ và đọc vai trò từ phiên đăng nhập. Mã chọn màn hình người mua, gian hàng hoặc tài xế theo vai trò, rồi gửi yêu cầu đến cùng backend như web. App lưu thông tin phiên bằng kho bảo mật của thiết bị. Quyền thực sự vẫn được quyết định tại API và admin dùng giao diện web.

**Mở code ở đâu.** `mobile/binh_an_mart/lib/main.dart:_saveSession` và `mobile/binh_an_mart/lib/device_store.dart:saveSession`.

**16. Câu hỏi — Docker và Render giúp chạy demo ra sao?**

**Trả lời gợi ý.** Dockerfile đóng gói Python, thư viện, backend và dữ liệu mẫu. Render chạy một instance với health check ở `/health` và cấp URL HTTPS cho web lẫn điện thoại. Cấu hình repo dùng gói Free và thư mục dữ liệu tạm ở `/data`. Khi khởi động trên cơ sở dữ liệu trống, ứng dụng nạp lại demo.

**Mở code ở đâu.** `Dockerfile:1`, `render.yaml:1` và `app/main.py:initialize_production_database`.

### D Nghiệp vụ ký quỹ và tem QR

**17. Câu hỏi — Vì sao một giỏ hàng có thể sinh nhiều đơn?**

**Trả lời gợi ý.** Một giỏ có thể chứa món của nhiều gian hàng. Backend gộp số lượng theo mã sản phẩm, lấy giá từ cơ sở dữ liệu rồi nhóm các món theo shop. Mỗi shop có đơn, phí vận chuyển và ký quỹ riêng nên đóng gói và nhận tiền độc lập. Đơn giá trong dòng đơn là giá tại lúc đặt.

**Mở code ở đâu.** `app/modules/order/service.py:process_checkout` và `app/modules/order/service.py:quote_shipping`.

**Cô có thể hỏi tiếp.** Hai khách mua món cuối cùng thì sao? Mỗi lần trừ kho chỉ thành công nếu hàng còn đủ ngay lúc cập nhật.

**18. Câu hỏi — HMAC-SHA256 là gì và tem chứa gì?**

**Trả lời gợi ý.** HMAC dùng khóa bí mật và SHA-256 để tạo mã xác thực cho thông điệp. Máy chủ dùng khóa của shop cùng mã đơn, mã shop, thời gian và chuỗi ngẫu nhiên để tính mã. JSON chứa các giá trị đó và mã xác thực được mã hóa biểu diễn bằng Base64 rồi đưa vào QR. Base64 có thể đọc ngược, nên em không đưa khóa shop vào tem.

**Mở code ở đâu.** `app/security.py:generate_package_token`.

**19. Câu hỏi — Vì sao dùng HMAC thay vì chữ ký số khóa công khai?**

**Trả lời gợi ý.** Cả cấp tem lẫn kiểm tra tem đều do máy chủ của sàn thực hiện. HMAC phù hợp vì máy chủ giữ một bí mật của từng shop và dùng bí mật đó cho cả hai thao tác. Nếu cần bên ngoài tự xác minh mà không được cấp khóa tạo tem, em sẽ cân nhắc chữ ký số với cặp khóa riêng và công khai. Trong bản này, điện thoại gửi mã lên máy chủ để kiểm tra.

**Mở code ở đâu.** `app/security.py:verify_package_token` và `app/models.py:Shop`.

**20. Câu hỏi — Máy chủ kiểm tra tem theo những bước nào?**

**Trả lời gợi ý.** Ở phía người mua, máy chủ giải mã Base64 và đọc mã đơn, mã shop. Nó tìm đơn, kiểm tra đúng chủ đơn và lấy khóa shop để tính lại HMAC, so sánh bằng hàm so sánh hằng thời gian rồi kiểm tra tuổi tem. Sau đó nó đối chiếu shop của đơn và toàn bộ token đã cấp cho kiện. Bước nhận kiện còn kiểm tra đơn đang giao và kiện đã được tài xế lấy.

**Mở code ở đâu.** `app/modules/buyer/service.py:load_buyer_label` và `app/security.py:verify_package_token`.

**21. Câu hỏi — Vì sao một tem có thể quét hai chặng mà vẫn chặn dùng lại?**

**Trả lời gợi ý.** Hai lần quét là hai hành động có điều kiện khác nhau. Tài xế chỉ lấy kiện còn ở `CREATED`, còn người mua chỉ nhận kiện ở `PICKED_UP` với đơn đang giao. Tem phải đúng bản đã lưu cho đơn. Nếu người mua gửi lại khi kiện đã nhận, API có thể báo đã xác nhận trước đó và không sinh thêm lần giải ngân.

**Mở code ở đâu.** `app/modules/shipper/service.py:process_shipper_pickup` và `app/modules/buyer/service.py:process_buyer_verification`.

**22. Câu hỏi — Nhiều yêu cầu cùng lúc có thể trả tiền hai lần không?**

**Trả lời gợi ý.** Nhánh hoàn tất dùng câu cập nhật có điều kiện để đổi đơn từ `DELIVERED_VERIFIED` sang `COMPLETED`. Hàm trả tiền cũng cập nhật dòng ký quỹ với điều kiện chưa `RELEASED` hoặc `REFUNDED`. Chỉ yêu cầu cập nhật được dòng mới cộng ví và ghi `PAYOUT_RELEASE`. Nhánh nhận kiện có cập nhật tương tự trên trạng thái kiện, còn bài test kiểm tra ví và số dòng chi trả.

**Mở code ở đâu.** `app/modules/escrow/service.py:credit_shop_payout` và `tests/test_delivery_verification.py:test_simultaneous_scans_pay_the_shop_exactly_once`.

**23. Câu hỏi — Ba ngày kiểm tra tính từ khi nào, ai tự giải ngân?**

**Trả lời gợi ý.** Mốc bắt đầu là lúc khách xác nhận nhận kiện, khi backend đặt `release_at` theo UTC. Khách xác nhận đúng hàng thì hoàn tất sớm. Khi máy chủ đang chạy, tác vụ nền duyệt định kỳ mỗi 10 phút và chỉ chọn đơn đã nhận kiện, còn giữ tiền và đã đến hạn. Admin có điểm cuối để chạy lượt kiểm tra ngay.

**Mở code ở đâu.** `app/modules/buyer/service.py:process_buyer_verification`, `app/modules/escrow/service.py:release_due_escrows` và `app/main.py:auto_release_loop`.

**Cô có thể hỏi tiếp.** Có đúng giây tròn ba ngày không? Lượt nền kế tiếp xử lý khi máy chủ còn chạy và dữ liệu vẫn còn.

**24. Câu hỏi — COD khác trả trước thế nào?**

**Trả lời gợi ý.** Đơn COD tạo ký quỹ `AWAITING_COD` vì chưa thu tiền. Màn hình kiểm tra tem cho khách thấy số phải trả, rồi sau khi khách xác nhận nhận kiện, bản mẫu ghi nhận COD đã thu và chuyển sang `HELD`. Khoản này tiếp tục chờ khách kiểm tra hàng như đơn trả trước. Việc thu và chuyển tiền ở đây là mô phỏng.

**Mở code ở đâu.** `app/modules/order/service.py:process_checkout` và `app/modules/buyer/service.py:process_buyer_verification`.

**25. Câu hỏi — Phí sàn và số dư ví được tính thế nào?**

**Trả lời gợi ý.** Số tiền ký quỹ của một đơn bằng tiền hàng cộng phí vận chuyển trong bản mẫu. Khi trả tiền, backend lấy tỷ lệ phí của shop, mặc định 5%, rồi cộng phần còn lại vào ví shop. Ví dụ ký quỹ 100.000 đồng với phí 5% thì shop được cộng 95.000 đồng. Sổ ví ghi số tiền và số dư sau giao dịch.

**Mở code ở đâu.** `app/modules/escrow/service.py:credit_shop_payout` và `app/models.py:WalletTransaction`.

**26. Câu hỏi — Ai được khiếu nại và admin phân xử thế nào?**

**Trả lời gợi ý.** Chỉ người mua của đơn được gửi một khiếu nại khi đơn đang giao, giao thất bại hoặc đã nhận kiện nhưng chưa hoàn tất. Nếu tiền đang giữ thì chuyển sang đóng băng. Admin có thể hoàn tiền, gắn cờ gian lận kèm hoàn tiền, bác hoặc xử lý theo hướng trả cho shop. Nhánh có lợi cho shop chỉ trả tiền khi khách đã nhận kiện, còn đơn chưa nhận quay về trạng thái cũ và tiếp tục giao.

**Mở code ở đâu.** `app/modules/dispute/service.py:file_dispute` và `app/modules/dispute/service.py:resolve_dispute`.

**Cô có thể hỏi tiếp.** Nếu tiền đã được trả rồi mới hoàn theo thao tác admin? Sổ ví ghi thu hồi bằng `PAYOUT_CLAWBACK`.

**27. Câu hỏi — Điểm gian lận được tính ra sao?**

**Trả lời gợi ý.** Đây là điểm cảnh báo tính từ bản ghi. Với shop và tài xế, khiếu nại liên quan chưa bị bác cộng 15 điểm mỗi vụ, kể cả vụ đang mở theo điều kiện trong code. Shop bị gắn cờ gian lận cộng thêm 40, tài khoản có nhật ký nghi tem sai cộng 25 mỗi lần, tài xế cộng 10 mỗi kiện đang ở trạng thái giao thất bại. Điểm được chặn trên ở 100 nên em dùng nó để rà soát, còn kết luận do admin.

**Mở code ở đâu.** `app/modules/dispute/service.py:calculate_user_fraud_score`.

**28. Câu hỏi — Giao thất bại, giao lại và hủy khác nhau thế nào?**

**Trả lời gợi ý.** Tài xế phụ trách có thể báo thất bại khi kiện đang giao và ghi lý do. Khi giao lại, cùng tài xế đưa đơn và kiện về trạng thái đang giao, dùng lại tem của kiện đó. Hủy trước khi lấy kho trả hàng về tồn và xử lý ký quỹ. Em sẽ chỉ thêm điều kiện hiện tại của hàm hủy nếu cô hỏi về việc đơn từng báo giao thất bại.

**Mở code ở đâu.** `app/modules/shipper/service.py:reattempt_delivery` và `app/modules/order/service.py:cancel_order_and_refund`.

### E Bảo mật

**29. Câu hỏi — Vì sao lưu mật khẩu bằng bcrypt?**

**Trả lời gợi ý.** Khi tạo tài khoản, hệ thống dùng bcrypt với salt ngẫu nhiên để lưu bản băm. Khi đăng nhập, bcrypt kiểm tra mật khẩu nhập với bản băm đã lưu. Bcrypt cố ý tốn thời gian nên làm việc thử nhiều mật khẩu từ bản băm trở nên tốn kém hơn.

**Mở code ở đâu.** `app/security.py:hash_password` và `app/security.py:verify_password`.

**30. Câu hỏi — Giới hạn 5 lần đăng nhập tính như thế nào?**

**Trả lời gợi ý.** Backend lưu lần sai theo cặp IP và email chữ thường trong 60 giây gần nhất. Lần sai thứ năm trả 429 và các lần tiếp theo bị chặn khi vẫn đủ số lần sai trong cửa sổ thời gian. Đăng nhập thành công xóa bộ đếm của cặp đó. Bộ đếm nằm trong bộ nhớ tiến trình nên mất khi khởi động lại.

**Mở code ở đâu.** `app/modules/auth/router.py:check_login_rate_limit` và `app/modules/auth/router.py:login_user`.

**31. Câu hỏi — Đổi mật khẩu làm token cũ mất hiệu lực thế nào?**

**Trả lời gợi ý.** JWT có trường `tv` lấy từ `token_version` của người dùng. Khi đổi hoặc đặt lại mật khẩu, hệ thống tăng phiên bản trong cơ sở dữ liệu. Lần gọi API tiếp theo sẽ bị từ chối nếu hai giá trị lệch nhau dù JWT cũ còn hạn. Đổi mật khẩu khi đang đăng nhập cấp lại JWT mới cho thiết bị đang dùng.

**Mở code ở đâu.** `app/modules/auth/router.py:revoke_sessions` và `app/modules/auth/dependencies.py:get_current_user`.

**32. Câu hỏi — IDOR là gì, em chặn chỗ nào?**

**Trả lời gợi ý.** IDOR là tình huống người dùng truy cập đối tượng mình không có quyền, chẳng hạn một đơn của tài khoản khác. Quyền vai trò Buyer chỉ cho biết đây là người mua, nên backend còn so mã người mua trên đơn với mã tài khoản hiện tại. Tương tự, code xem đơn kiểm tra shop sở hữu hoặc tài xế được gán và cho phép admin. Máy chủ thực thi kiểm tra này dù giao diện có ẩn nút hay không.

**Mở code ở đâu.** `app/modules/order/router.py:get_order_for_user` và `app/modules/dispute/service.py:file_dispute`.

**33. Câu hỏi — XSS là gì và trang quản trị xử lý bằng cách nào?**

**Trả lời gợi ý.** XSS xảy ra khi trình duyệt diễn giải dữ liệu nhập từ người dùng thành mã có thể chạy. Ví dụ lý do khiếu nại được hiển thị ở trang quản trị nên cần xử lý trước khi chèn vào HTML. Mã dùng hàm escape để ký tự đặc biệt được hiển thị thành chữ. Em có thể chỉ vào hàm và vị trí hiển thị lý do.

**Mở code ở đâu.** `app/static/js/admin_dashboard.js:escapeText` và `app/static/js/app.js:escapeHtml`.

**34. Câu hỏi — Upload ảnh kiểm tra gì?**

**Trả lời gợi ý.** Máy chủ đọc tối đa giới hạn cộng một byte và trả 413 nếu quá 5 MB theo cấu hình. Pillow mở và kiểm tra nội dung, sau đó backend chỉ chấp nhận JPEG, PNG hoặc WEBP. Tệp được đặt tên ngẫu nhiên và lấy phần mở rộng từ định dạng thật. Đường dẫn trả về nằm dưới thư mục ảnh tải lên.

**Mở code ở đâu.** `app/uploads.py:save_image_upload` và `tests/test_security_regressions.py:test_upload_accepts_a_real_image`.

**35. Câu hỏi — Địa chỉ và số điện thoại được che ở đâu?**

**Trả lời gợi ý.** Khi đặt đơn, backend tạo bản số điện thoại đã che. Vận đơn in dùng số đó và địa chỉ đã rút gọn, còn API vận đơn yêu cầu shop sở hữu đơn hoặc admin. Tài xế chưa được gán chỉ thấy địa chỉ đã che trong danh sách. Khi lấy kiện, tài xế phụ trách có thể xem địa chỉ giao đầy đủ.

**Mở code ở đâu.** `app/modules/discovery/privacy.py:mask_street_address`, `app/modules/discovery/router.py:generate_privacy_waybill` và `app/modules/shipper/router.py:address_for`.

**36. Câu hỏi — Nhật ký kiểm toán chỉ ghi thêm được đảm bảo đến đâu?**

**Trả lời gợi ý.** Hệ thống thêm bản ghi cho các sự kiện như tạo tem, quét nhận kiện, giải ngân và phân xử. Model chặn cập nhật hoặc xóa bản ghi qua các sự kiện mapper của ORM và có test kiểm tra. Người có quyền sửa trực tiếp tệp SQLite vẫn là một rủi ro. Nhật ký kiểm toán dùng truy vết hành động, còn lịch sử trạng thái giúp đọc các mốc của đơn.

**Mở code ở đâu.** `app/models.py:_reject_audit_change` và `tests/test_security_regressions.py:test_audit_log_is_append_only`.

**37. Câu hỏi — Mật khẩu admin khi triển khai lấy ở đâu?**

**Trả lời gợi ý.** Ở lần nạp dữ liệu production đầu tiên, backend lấy `ADMIN_DEMO_PASSWORD` từ biến môi trường và lưu bản băm. Nếu bỏ trống, backend sinh mật khẩu ngẫu nhiên. Thay biến môi trường không tự đổi mật khẩu trong cơ sở dữ liệu đã có người dùng. Đăng ký công khai cũng chặn việc tự chọn vai trò Admin.

**Mở code ở đâu.** `app/main.py:initialize_production_database`, `set_admin_password.py:apply_admin_password` và `app/modules/auth/router.py:register_user`.

### F Kiểm thử

**38. Câu hỏi — Bộ 108 ca pytest được chia thế nào?**

**Trả lời gợi ý.** Có 1 ca đầu cuối đi qua bốn vai trò, 11 ca giao nhận và xác thực tem, 37 ca hồi quy bảo mật và nghiệp vụ. Còn 9 ca API cửa hàng, 9 ca catalog, 1 ca seed bổ sung, 14 ca tính năng mới (OTP, danh mục, biến thể, voucher, hỏi đáp), 13 ca kênh người bán và 13 ca tìm kiếm không dấu và kiểm tra dữ liệu đặt hàng. Một hàm có thể sinh nhiều ca do pytest chạy với nhiều bộ tham số. Cấu hình kiểm thử trỏ sang SQLite tạm vì script seed cơ bản có thao tác xóa bảng.

**Mở code ở đâu.** `conftest.py:6`, `test_system_flow.py:test_full_e2e_security_and_escrow_flow` và `tests/test_security_regressions.py:test_upload_rejects_non_images_and_oversized_files`.

**39. Câu hỏi — Độ phủ 91% nghĩa là gì?**

**Trả lời gợi ý.** Báo cáo đo phần mã Python trong thư mục app, với 3.284 câu lệnh tính độ phủ và 289 câu lệnh chưa được chạy trong các ca đo. Tỷ lệ phần được chạy làm tròn là 91%. Một dòng được chạy vẫn có thể xử lý sai, nên em nhìn thêm các kiểm tra kết quả cụ thể. Con số này dành cho backend trong lần đo của báo cáo.

**Mở code ở đâu.** `test_system_flow.py:test_full_e2e_security_and_escrow_flow`. Xem thêm báo cáo v4 bảng 4.1.

**40. Câu hỏi — Kiểm thử mô phỏng tấn công xác nhận điều gì?**

**Trả lời gợi ý.** Các test gửi tình huống sai trên dữ liệu thử, ví dụ tem không hợp lệ, người ngoài đơn đọc chi tiết hoặc tệp giả ảnh. Em kiểm tra cả phản hồi lẫn hệ quả nghiệp vụ. Ví dụ tem sai phải bị từ chối và số dư ví giữ nguyên. Một số trường hợp còn kiểm tra sự kiện được ghi vào nhật ký.

**Mở code ở đâu.** `tests/test_delivery_verification.py:test_token_signed_with_wrong_key_is_rejected` và `tests/test_security_regressions.py:test_only_parties_to_an_order_can_read_it`.

**41. Câu hỏi — Nêu một lỗi từng phát hiện và cách sửa.**

**Trả lời gợi ý.** Trước đây API quên mật khẩu trả mã khôi phục trong phản hồi. Bản sửa dùng cùng thông báo cho email tồn tại hoặc không tồn tại, và chỉ ghi mã vào log máy chủ để mô phỏng email. Test kiểm tra phản hồi không có mã và giống nhau cho cả hai trường hợp. Khi triển khai thật cần gửi mã qua kênh đã xác minh và bỏ việc ghi mã vào log.

**Mở code ở đâu.** `app/modules/auth/router.py:forgot_password_request` và `tests/test_security_regressions.py:test_forgot_password_response_does_not_contain_token`. Có thể mở commit `58b297f`.

**42. Câu hỏi — 54 ca Flutter kiểm tra phần nào?**

**Trả lời gợi ý.** Bộ này kiểm tra API client, mô hình dữ liệu, giỏ hàng, đăng nhập, giao nhận, kết nối máy chủ và giao diện cửa hàng. Trong đó có 7 ca về màn hình Thanh toán và lưu địa chỉ, gồm điền sẵn, kiểm tra dữ liệu và chặn bấm “Đặt hàng” hai lần. Ca giao hàng được lặp ở hai bề rộng màn hình. Một số ca dùng HTTP giả lập để kiểm nội dung yêu cầu và phản ứng của UI. Em vẫn chạy demo trên điện thoại để kiểm tra kết nối và camera thực.

**Mở code ở đâu.** `mobile/binh_an_mart/test/api_client_test.dart:main`, `mobile/binh_an_mart/test/packages_screen_test.dart:main` và `mobile/binh_an_mart/test/storefront_widget_test.dart:main`.

**43. Câu hỏi — Em đo hiệu năng như thế nào và đọc P95 ra sao?**

**Trả lời gợi ý.** Script gửi lần lượt các yêu cầu HTTP vào máy chủ cục bộ đã nạp dữ liệu, rồi đo thời gian phản hồi thành mili giây. Trung vị là mốc giữa, còn P95 là mốc mà khoảng 95% mẫu có thời gian nhỏ hơn hoặc bằng. Báo cáo ghi kiểm tra tem có trung vị 7,7 ms, nhận kiện 25,2 ms và đăng nhập 312,0 ms. Đăng nhập mất nhiều thời gian hơn do bcrypt. Kết quả phản ánh phép đo tuần tự trên máy thử, còn khả năng chịu tải đồng thời cần đo riêng.

**Mở code ở đâu.** `tests/perf_measure.py:timed` và `tests/perf_measure.py:main`. Xem thêm báo cáo v4 bảng 4.5.

### G Dữ liệu mẫu

**44. Câu hỏi — Vì sao làm lại danh mục sản phẩm?**

**Trả lời gợi ý.** Em cần dữ liệu đa dạng để thử tìm kiếm, lọc danh mục và mua hàng qua nhiều shop. Danh mục mới dùng tên riêng, mô tả tiếng Việt, giá mẫu và ảnh được lưu trong repo. Ảnh có sẵn giúp demo local vẫn hiển thị khi mất Internet. Ca kiểm thử rà tên, ảnh và sự tồn tại của các tệp ảnh.

**Mở code ở đâu.** `data/catalog.json:1`, `tools/build_catalog.py:1` và `tests/test_catalog.py:_assert_catalog`.

**45. Câu hỏi — Dữ liệu, ảnh và quyền sử dụng từ đâu?**

**Trả lời gợi ý.** Repo ghi các nguồn DummyJSON, Fake Store API, Open Food Facts, Open Beauty Facts và Open Library Covers. Với hai nguồn Facts, tệp ghi nguồn nêu ảnh theo CC BY-SA 3.0 và cơ sở dữ liệu theo ODbL 1.0. Giấy phép MIT của repo nguồn thử nghiệm không xác nhận quyền đối với ảnh và nhãn hiệu của bên thứ ba. Bìa sách cũng phụ thuộc từng ấn bản và chủ sở hữu, nên em chỉ nói đúng phạm vi ảnh minh họa của demo.

**Mở code ở đâu.** `app/static/catalog/CREDITS.md:1` và `tools/fetch_catalog_sources.py:1`.

**46. Câu hỏi — Ba script seed và làm mới danh mục khác nhau ở đâu?**

**Trả lời gợi ý.** Chạy riêng seed cơ bản sẽ xóa và tạo lại bảng demo, rồi tạo tài khoản và danh mục cơ bản. Seed bổ sung thêm shop, sản phẩm và đơn mẫu, có kiểm tra để chạy lại không nạp trùng. Script làm mới danh mục chạy trên dữ liệu hiện có, giữ ID và tồn kho của sản phẩm đã có đơn hoặc đánh giá, rồi thay thông tin hiển thị. Đơn cũ vẫn giữ đơn giá ban đầu trong dòng hàng.

**Mở code ở đâu.** `seed_data.py:seed`, `seed_extra.py:seed_extra` và `refresh_catalog.py:refresh_catalog`.

### H Hạn chế và hướng phát triển

**47. Câu hỏi — Nếu có thêm thời gian em sẽ ưu tiên gì?**

**Trả lời gợi ý.** Em sẽ ưu tiên lưu dữ liệu bền vững, sao lưu và kiểm tra khôi phục để tránh mất đơn sau khởi động lại. Tiếp theo em hoàn thiện sổ giao dịch và đối soát với đối tác thanh toán trước khi đưa tiền thật vào. Em cũng muốn gửi thông báo thật và lưu bằng chứng nhận hàng có phân quyền. Sau đó em đo tải đồng thời để quyết định cần tối ưu chỗ nào.

**Mở code ở đâu.** `render.yaml:7`, `app/models.py:WalletTransaction` và `tests/perf_measure.py:main`. Xem thêm báo cáo v4 mục 5.2–5.3.

### I Câu hỏi khó

**48. Câu hỏi — Tem hợp lệ mà hàng bên trong đã bị tráo thì sao?**

**Trả lời gợi ý.** Tem hợp lệ chứng minh mã khớp với bản máy chủ đã cấp cho đúng đơn và shop. Nếu có người giữ nguyên tem nhưng đổi hàng bên trong, phép kiểm tra mã vẫn có thể thành công. Người mua cần xem dấu niêm phong, mở hộp kiểm tra và gửi bằng chứng nếu có vấn đề. Sàn còn giữ tiền để admin có thể phân xử.

**Mở code ở đâu.** `app/modules/buyer/service.py:load_buyer_label` và `app/modules/dispute/service.py:file_dispute`.

**49. Câu hỏi — Sàn giữ tiền như vậy có hợp pháp không?**

**Trả lời gợi ý.** Đây là sản phẩm mẫu, ký quỹ và hoàn tiền là những thay đổi sổ ghi nhận trong cơ sở dữ liệu, còn QR thanh toán là giả lập. Bản demo không nhận tiền thật. Nếu triển khai dịch vụ giữ tiền thật, em cần làm rõ nghĩa vụ pháp lý và giấy phép trung gian thanh toán, hoặc hợp tác với đơn vị được cấp phép theo mô hình phù hợp.

**Mở code ở đâu.** `app/modules/escrow/router.py:generate_mock_payment_qr` và `app/models.py:EscrowWallet`.

**50. Câu hỏi — Nếu máy chủ bị xâm nhập thì HMAC còn bảo vệ được gì?**

**Trả lời gợi ý.** Bảo đảm của HMAC dựa trên việc khóa còn bí mật. Nếu kẻ xâm nhập đọc được khóa shop hoặc sửa cơ sở dữ liệu, họ có thể làm mất độ tin cậy của tem và quá trình đối chiếu. Em sẽ cô lập hệ thống, rà soát dữ liệu và log, thay khóa bị lộ, rồi cấp lại phiên và tem chịu ảnh hưởng. Bản demo cần thêm cơ chế vận hành để thực hiện quy trình đó.

**Mở code ở đâu.** `app/models.py:Shop`, `app/config.py:load_secret_key` và `app/modules/buyer/service.py:load_buyer_label`.

**51. Câu hỏi — Em có tự làm hết hay dùng AI?**

**Trả lời gợi ý.** Em có dùng công cụ AI hỗ trợ xây dựng một số phần. Em sẽ nói rõ các phần em trực tiếp làm hoặc kiểm tra dựa trên việc em thực sự đã làm. Em có thể mở hàm checkout và giải thích cách tách đơn theo shop. Em có thể chỉ chỗ đối chiếu chữ ký và tem đã cấp. Em cũng có thể mở câu cập nhật có điều kiện và ca test để giải thích vì sao ví chỉ được cộng một lần.

**Mở code ở đâu.** `app/modules/order/service.py:process_checkout`, `app/modules/buyer/service.py:load_buyer_label` và `app/modules/escrow/service.py:credit_shop_payout`.

**52. Câu hỏi — Nếu có một triệu người dùng thì em làm gì?**

**Trả lời gợi ý.** Trước hết em cần biết tải đồng thời, tỷ lệ đọc và ghi, cùng số đơn vào giờ cao điểm. Em sẽ kiểm thử tải, đưa tìm kiếm và phân trang xuống cơ sở dữ liệu, rồi cân nhắc PostgreSQL cho ghi đồng thời và Redis cho giới hạn đăng nhập dùng chung. Tiến trình giải ngân nên chạy theo lịch bền vững và vẫn giữ điều kiện chống chi hai lần. Một triệu tài khoản cần số đo tải thực tế để biết cần bao nhiêu tài nguyên.

**Mở code ở đâu.** `app/modules/discovery/router.py:search_and_discover_products` và `app/main.py:auto_release_loop`.

**53. Câu hỏi — Vì sao dùng SQLite cho bài này?**

**Trả lời gợi ý.** SQLite đặt dữ liệu trong một tệp nên dễ chạy trên laptop và dễ dựng lại dữ liệu mẫu. Bài chạy một tiến trình và dùng SQLAlchemy để thực hiện truy vấn, giao dịch và cập nhật có điều kiện. Khi nhiều thao tác ghi tranh nhau, SQLite có giới hạn về đồng thời. Nếu chuyển cơ sở dữ liệu, em vẫn phải thử lại schema, giao dịch, đồng thời và sao lưu.

**Mở code ở đâu.** `app/config.py:Settings`, `app/database.py:ensure_columns` và `render.yaml:14`.

## Kịch bản demo 5–7 phút

Máy chủ dùng cho cả web và điện thoại là **https://binh-an-mart.onrender.com**. Đăng nhập sẵn shop trên máy tính, còn điện thoại bắt đầu bằng phiên người mua. Dùng cửa sổ hoặc hồ sơ trình duyệt riêng cho từng vai trò web để tránh ghi đè phiên. Chuẩn bị một món TechStore còn hàng và ghi mã đơn ngay sau khi đặt. Luồng chính dưới đây dùng **Ví của sàn** để thao tác nhanh.

| Vai trò | Tài khoản demo | Nơi đăng nhập |
| --- | --- | --- |
| Người mua | `buyer2@customer.vn` · `Password123!` | App → **Tôi → Đăng nhập** |
| Gian hàng | `shop1@techstore.vn` · `Password123!` | Web → `/shop/login` |
| Tài xế | `shipper@fastship.vn` · `Password123!` | App → **Tôi → Đăng nhập** sau khi thoát phiên mua |
| Quản trị | `admin@ecommerce.vn` · mật khẩu em đã đặt trên Render | Web → `/admin/login` |

### 0:00–1:15 Đặt đơn trên điện thoại

Trong app, **Cài đặt máy chủ → Địa chỉ máy chủ**, nhập URL gốc, bấm **Kiểm tra kết nối → Lưu địa chỉ** nếu chưa cấu hình. Với tài khoản người mua, tìm **TechStore**, chọn một sản phẩm của shop, mở chi tiết → **Thêm vào giỏ**. Mở **Giỏ hàng**, tích món → **Mua hàng (1)** → nhập địa chỉ và số điện thoại mẫu → chọn **Ví của sàn** → **Đặt hàng → Xem Đơn mua**. Ghi mã đơn và tổng tiền.

**Nói.** “Đây là đơn trả trước mô phỏng. Máy chủ tạo khoản đang giữ theo đơn. Shop chưa được cộng tiền.”

### 1:15–2:15 Đóng gói và giữ tem trên màn hình máy tính

Trong tab shop ở `/shop`, tải lại trang → **Đơn Hàng Cần Xử Lý & Xuất Tem QR** → tìm đúng mã đơn → **Đóng Gói & Xuất QR**. Vận đơn mở sau khi đóng gói. Nếu đóng cửa sổ vận đơn, mở lại bằng **In Tem Vận Đơn**. Chỉ vào địa chỉ, số điện thoại đã che và giữ QR trên màn hình để điện thoại quét.

**Nói.** “Tem chứa mã đơn, mã shop, dấu thời gian, chuỗi ngẫu nhiên và mã xác thực. Khóa bí mật vẫn ở máy chủ.”

### 2:15–3:25 Tài xế quét lấy kiện

Điện thoại → **Tôi → Đăng xuất** rồi **Tôi → Đăng nhập** bằng tài khoản tài xế. Trong **Giao hàng**, chọn thẻ đúng mã đơn ở danh sách kiện chờ lấy → **Quét lấy hàng** → đưa camera về QR trên máy tính. Cấp quyền camera nếu được hỏi và kiểm tra kết quả đã lấy hàng. Có thể dùng nút quét chung ở màn hình giao hàng nếu đã xác định đúng tem.

**Nói.** “Máy chủ xác thực tem, gán người giao và chuyển đơn sang đang giao. Tiền vẫn giữ nguyên.”

### 3:25–4:55 Cho thấy tem giả bị từ chối rồi nhận kiện

Thoát phiên tài xế bằng biểu tượng **Đăng xuất** ở góc trên màn hình **Giao hàng**, trở lại **Tôi → Đăng nhập** với tài khoản người mua. Mở **Tôi → Đơn mua → Đang giao → Quét tem nhận hàng** trên đúng đơn. Chọn **Nhập mã thủ công**, nhập `TEM-DEMO-SAI!`, bấm **Xác thực tem**. Cho cô xem app từ chối vì sai định dạng và đơn chưa chuyển trạng thái. Đây là mã giả minh họa, còn các ca pytest kiểm tra riêng trường hợp tem đã sửa nội dung hoặc sai HMAC.

Bấm **Quét lại** nếu màn hình báo lỗi đang hiện, rồi dùng camera quét QR thật đang mở trên máy tính. Đối chiếu **Tem hợp lệ**, mã đơn, shop, món và tiền cần trả khi nhận. Bấm **Xác nhận nhận kiện** rồi mở **Kiểm tra hàng**.

**Nói.** “Kiểm tra tem chỉ đọc thông tin. Sau khi em xác nhận nhận kiện, đơn sang giai đoạn kiểm tra hàng và hạn giữ tiền bắt đầu. Bản demo trả trước nên tiền cần trả lúc giao là 0.”

### 4:55–6:30 Xác nhận đúng hàng và đối chiếu ví

Trong thẻ đơn thuộc **Kiểm tra hàng**, chỉ hạn đang hiển thị và nút **Khiếu nại**. Bấm **Đã nhận đúng hàng → Xác nhận**, sau đó mở **Hoàn thành**. Quay về web shop, đóng vận đơn nếu đang mở, tải lại trang và mở **Sổ Biến Động Ví**. Đối chiếu mã đơn và giao dịch giải ngân vừa ghi.

**Nói.** “Bây giờ đơn đã hoàn thành và ví shop được cộng số tiền sau phí. Nếu khách im lặng, máy chủ có thể tự xử lý sau hạn. Nếu có vấn đề, khách gửi khiếu nại trước khi xác nhận và admin xem hồ sơ để phân xử.” Nếu còn thời gian, mở sẵn tab admin để chỉ nhật ký. Không phát sinh phán quyết trên đơn chính vì đơn đã hoàn tất.

### Nếu demo lỗi thì làm gì

- **Render đang ngủ.** Mở trang chủ và `/health` sớm 1–2 phút. Chờ trạng thái `healthy`, tải lại trang và thử **Kiểm tra kết nối** trong app.
- **Dữ liệu reset giữa buổi.** Tab cũ có thể đang hiện đơn không còn trên máy chủ. Tải lại, đăng nhập lại nếu cần và tạo đơn mới. Dùng mã đơn mới xuyên suốt. Tài khoản demo được nạp lại khi SQLite trống.
- **Camera hoặc clipboard trục trặc.** Dùng **Sao Chép Mã Token** trên vận đơn và chuyển riêng mã của đơn demo sang điện thoại, rồi chọn **Nhập mã thủ công → Xác thực tem**. Để tránh cầm nhiều thiết bị, có thể mở tài xế web ở `/shipper` trong hồ sơ trình duyệt riêng. Nếu báo lỗi sau nút đặt hàng, kiểm tra **Đơn mua** trước khi đặt lại.
- **Mất mạng hoặc máy chủ không lên.** Chuẩn bị từ trước một bản local với dữ liệu demo. Chạy `python run.py` bằng môi trường Python đã cài dependency, rồi dùng web tại `http://127.0.0.1:8000`. `run.py` chỉ lắng nghe loopback. Muốn app điện thoại kết nối qua Wi-Fi, dùng lệnh Uvicorn bind `0.0.0.0` trong README Android và nhập IP LAN của laptop. Chỉ chạy seed cơ bản trên cơ sở dữ liệu demo có thể tạo lại.

Đối chiếu màn hình và nút trong `mobile/binh_an_mart/README.md:1`, `mobile/binh_an_mart/lib/ui/cart_checkout.dart:231`, `mobile/binh_an_mart/lib/ui/buyer_orders.dart:_receive`, `mobile/binh_an_mart/lib/ui/packages_screen.dart:_scan`, `app/static/js/shop_dashboard.js:packShopOrder` và `app/templates/shop_dashboard.html:112`.

## Checklist trước buổi vấn đáp

- [ ] Mở sớm trang chủ và `/health` để Render thức. Thử tải ảnh sản phẩm và kiểm tra app đang trỏ đúng URL.
- [ ] Đăng nhập sẵn buyer trên app, shop và admin ở từng hồ sơ trình duyệt. Nhớ tài khoản tài xế và mật khẩu admin trên Render. Chuẩn bị thông tin nhận hàng mẫu.
- [ ] Sạc điện thoại và laptop, thử camera, chuẩn bị mã giả và cách chuyển riêng token của đơn demo sang điện thoại nếu cần.
- [ ] Chọn một món TechStore còn hàng. Tập nhìn mã đơn, trạng thái và giao dịch ví ở đúng màn hình.
- [ ] Mở VS Code ở các hàm checkout, cấp tem, kiểm tem, nhận kiện, giải ngân và ở một ca kiểm thử hồi quy.
- [ ] Chuẩn bị local và kiểm tra trước dữ liệu mẫu. Mang bản báo cáo, mở sẵn sơ đồ và bảng kết quả kiểm thử.
- [ ] Soát trang **Nhiệm vụ báo cáo môn học** trong bản v4 đang mang theo. Trang đó còn dòng về quản lý nhà hàng và AI, trong khi phần đề tài và nội dung chính là Bình An Mart.

## Bảng tra cứu nhanh các con số

| Chỉ số | Giá trị và căn cứ |
| --- | --- |
| Pytest | **108 ca** sau khi tính tham số hóa. Báo cáo v6 bảng 4.1 ghi 108 đạt. |
| Coverage backend | **91%**, 3.284 câu lệnh, 289 chưa phủ. Báo cáo v6 bảng 4.1. |
| Nhóm lỗi | **25 nhóm đã phát hiện và khắc phục** theo báo cáo v4 mục 4.3.3. Một nhóm có thể bao gồm nhiều lỗi. |
| Flutter | **54 ca** đạt (thêm 11 ca: OTP, biến thể, voucher, kênh người bán), gồm 18 ca API client, 4 mô hình dữ liệu, 5 nghiệp vụ mua hàng, 7 về màn hình Thanh toán và lưu địa chỉ, 1 đăng nhập, 2 giao nhận theo bề rộng màn hình, 2 kết nối máy chủ và 4 widget cửa hàng. |
| Catalog | **606 sản phẩm, 8 danh mục** trong `data/catalog.json:1`. Nạp 366 cơ bản và thêm 240. |
| Shop | **12 shop mẫu**, 8 cơ bản và 4 bổ sung. `seed_data.py:_seed`, `seed_extra.py:seed_extra`. |
| CSDL | **12 bảng ORM** trong `app/models.py:56`. Danh mục là thuộc tính sản phẩm. |
| Backend | **10 module**, được gắn vào FastAPI tại `app/main.py:121`. |
| Kiểm tra hàng | **3 ngày** mặc định từ lúc nhận kiện. Quét hạn mỗi **10 phút** khi server chạy. `app/config.py:Settings`, `app/main.py:auto_release_loop`. |
| Phí sàn | **5%** mặc định. Giải ngân theo tỷ lệ của từng shop trên tiền ký quỹ. `app/modules/escrow/service.py:credit_shop_payout`. |
| Hạn tem | **90 ngày** theo tuổi tính từ dấu thời gian. `app/config.py:Settings`, `app/security.py:verify_package_token`. |
| Đăng nhập | **5 lần sai trong 60 giây** theo cặp IP và email. `app/modules/auth/router.py:login_user`. |
| Ảnh tải lên | **5 MB** theo thông báo, chính xác **5.242.880 byte**. `app/config.py:Settings`, `app/uploads.py:save_image_upload`. |

### Hiệu năng ghi trong báo cáo

Bảng 4.5 của báo cáo v4 ghi phép đo ngày 30/11/2026 trên Intel Core i5-1035G1, RAM 20 GB, dùng SQLite cục bộ mới nạp đủ 606 sản phẩm. Các cột thời gian tính theo mili giây. `tests/perf_measure.py:main` gửi yêu cầu tuần tự và tạo đơn mẫu để đo hai bước nhận kiện và giải ngân.

| Thao tác | Yêu cầu | Trung vị | P95 | Lớn nhất |
| --- | --- | --- | --- | --- |
| Chi tiết sản phẩm | 100 | 5,0 | 6,6 | 12,4 |
| Báo giá phí ship | 100 | 3,3 | 5,2 | 7,6 |
| Kiểm tra tem | 30 | 7,7 | 10,8 | 14,9 |
| Quét tem nhận kiện | 30 | 25,2 | 28,2 | 29,8 |
| Xác nhận và giải ngân | 30 | 25,0 | 28,7 | 30,2 |
| Danh sách trang 30 sản phẩm | 30 | 24,6 | 32,4 | 61,2 |
| Đăng nhập bcrypt | 20 | 312,0 | 321,5 | 322,1 |

## Bổ sung sau khi hoàn thiện 10 phân hệ

**B1. Câu hỏi — Hệ thống đã đủ 10 phân hệ theo đề chưa? Em kiểm chứng thế nào?**

**Trả lời gợi ý.** Đủ 10 phân hệ: Auth, Catalog, Search, Cart & Promotion, Order, Payment, Shipping, Seller Portal, Review, Admin. Em viết kịch bản kiểm thử hệ thống gửi yêu cầu HTTP thật tới máy chủ chạy trên bản sao cơ sở dữ liệu, mỗi phân hệ có luồng đúng và các tình huống cố ý sai. Lần rà đầu phát hiện 3 lỗi thật, sửa xong chạy lại đạt 154/154. Báo cáo v6 mục 4.5.4.

**Mở code ở đâu.** `phan_he_8/e2e_all.py, phan_he_8/e2e_seller.py`

**B2. Câu hỏi — Đăng nhập hai lớp hoạt động thế nào?**

**Trả lời gợi ý.** Người dùng bật TOTP bằng ứng dụng như Google Authenticator. Khi đã bật, bước mật khẩu không trả phiên mà trả otp_token sống 5 phút; bước hai gửi otp_token và mã 6 số. Mỗi phiên OTP chỉ dùng một lần, tối đa 5 lần nhập sai. Bật hoặc tắt 2FA tăng token_version nên mọi phiên cũ hết hiệu lực.

**Mở code ở đâu.** `app/modules/auth/router.py: login, login_otp, setup_totp`

**B3. Câu hỏi — Voucher được tính và giới hạn lượt dùng thế nào?**

**Trả lời gợi ý.** Máy chủ tự tính tiền giảm, không tin số liệu từ máy khách. Mỗi voucher có hạn dùng, đơn tối thiểu, tổng lượt và lượt mỗi người. Lượt được trừ bằng câu UPDATE có điều kiện used_count < usage_limit nên hai người không thể cùng dùng lượt cuối. Voucher sàn được chia theo tỷ lệ cho các đơn con; sàn chịu phần giảm này nên tiền shop nhận không bị giảm. Huỷ đơn thì trả lại lượt.

**Mở code ở đâu.** `app/modules/order/vouchers.py: claim_voucher, split_discount`

**B4. Câu hỏi — Vì sao gõ 'dien thoai' không dấu vẫn tìm ra 'điện thoại'?**

**Trả lời gợi ý.** SQLite chỉ phân biệt hoa thường với chữ không dấu và không biết bỏ dấu. Em đăng ký hàm vn_fold() cho mọi kết nối SQLite: chuyển đ thành d, tách dấu bằng Unicode NFD rồi bỏ, chuyển chữ thường. Câu truy vấn so sánh vn_fold(cột) với từ khoá đã bỏ dấu. Ký tự % và _ trong từ khoá được escape để không thành ký tự đại diện.

**Mở code ở đâu.** `app/textsearch.py, tests/test_search_and_checkout_input.py`

**B5. Câu hỏi — Lỗi nào em tìm ra ở lần rà soát cuối?**

**Trả lời gợi ý.** Từ chối gian hàng lại chuyển nhầm sang tạm khoá và người bán không gửi lại được hồ sơ; đặt hàng với địa chỉ trống vẫn được; tìm không dấu không ra kết quả. Ngoài ra web hiện [object Object] khi máy chủ báo lỗi dữ liệu và ứng dụng kiểm tra số điện thoại khác máy chủ. Khi đo lại hiệu năng, em còn thấy danh sách sản phẩm chậm đi (P95 khoảng 716 ms) vì máy chủ dựng đủ dữ liệu cho mọi sản phẩm rồi mới cắt trang; sửa xong còn khoảng 106 ms. Tất cả đã sửa và có test đi kèm (báo cáo v6, bảng 4.4, mục 26–32).

**Mở code ở đâu.** `tests/test_seller_portal.py, tests/test_search_and_checkout_input.py`
