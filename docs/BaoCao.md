# Báo cáo đồ án Mạng máy tính: BeDuyAI

Xây dựng ứng dụng theo dõi thời gian sử dụng thiết bị ở trẻ em. Lớp 25C01, Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM.

- Giảng viên: ThS. Đỗ Hoàng Cường, ThS. Huỳnh Thụy Bảo Trân
- Nhóm: Lê Khánh Trình, Nguyễn Phạm Phước Duy, Trần Đặng Minh Trí

Bản nộp là `BaoCao.docx`, nội dung giống tệp này.

## CHƯƠNG 1. GIỚI THIỆU

### 1.1. Bối cảnh
Trẻ từ 6 đến 11 tuổi dùng máy tính cho cả học tập lẫn giải trí. Khi không có giới hạn rõ ràng, trẻ dễ dùng máy quá lâu hoặc truy cập nội dung không phù hợp lứa tuổi. Nếu bị giám sát bí mật, trẻ mất niềm tin khi phát hiện và tìm cách vượt qua kiểm soát. Đồ án hướng tới một công cụ cho phép phụ huynh đặt giới hạn và cho trẻ biết rõ giới hạn đó.

### 1.2. Mục tiêu
Đồ án xây dựng BeDuyAI, hệ thống hỗ trợ phụ huynh và trẻ cùng quản lý thời gian sử dụng máy tính, theo đề tài OpenGuard Kids. Hệ thống có bốn nhóm chức năng:
1. Quản lý thời gian: hạn mức theo ngày thường và cuối tuần, lịch tuần 7×48 ô (mỗi ô 30 phút), nhắc khi còn 10, 5, 1 phút và 60 giây ân hạn để trẻ lưu bài.
2. Lọc ứng dụng và website: đối chiếu ứng dụng theo tên tiến trình và mã băm SHA-256; lọc tên miền bằng DNS proxy cục bộ, kèm SafeSearch.
3. Báo cáo: thời lượng theo ngày và tuần, ứng dụng và tên miền dùng nhiều nhất, số lần bị chặn, yêu cầu xin thêm giờ và nhật ký thay đổi.
4. Cấu hình và điều khiển từ xa: phụ huynh sửa quy tắc trên web, agent đồng bộ qua HTTPS; các lệnh khẩn (khóa máy, cộng giờ, xóa dữ liệu) được gửi qua WebSocket.

### 1.3. Nguyên tắc "Công cụ đồng hành, không phải phần mềm theo dõi lén"
Thiết kế tuân theo ba nguyên tắc. Thứ nhất, phần mềm luôn hiển thị biểu tượng ở khay hệ thống và không có chế độ ẩn. Thứ hai, trẻ xem được dữ liệu về mình: tài khoản `child` có trang "Hôm nay em đã dùng gì?" và nhật ký các lần đổi quy tắc. Thứ ba, dữ liệu thu thập được giữ ở mức tối thiểu: mỗi sự kiện chỉ gồm 7 trường theo đề; hệ thống không chụp màn hình, không đọc tin nhắn, không ghi phím và không lưu URL đầy đủ.

### 1.4. Phạm vi sử dụng hợp pháp
BeDuyAI chỉ dành cho thiết bị của trẻ em mà phụ huynh giám hộ hợp pháp. Thiết bị được ghép với tài khoản phụ huynh bằng mã 8 ký tự do phụ huynh tạo trên web; đây cũng là thời điểm hệ thống ghi nhận sự đồng ý. Không được cài đặt phần mềm để theo dõi máy tính của người lớn khác.

## CHƯƠNG 2. YÊU CẦU VÀ KIẾN TRÚC

### 2.1. Yêu cầu và mức đáp ứng

Bảng 2.1 đối chiếu yêu cầu chính của đề với kết quả hiện tại. Phụ lục kỹ thuật mạng M1 đến M6 nằm trong tệp `BaoCaoKyThuatMang.pdf` nộp kèm.

*Bảng 2.1. Yêu cầu chính và mức đáp ứng*

| Nhóm | Yêu cầu chính | Mức | Kết quả |
|---|---|---|---|
| F1 | Hạn mức ngày, lịch 7×48, nhắc khi còn 10, 5, 1 phút, ân hạn 60 giây | Bắt buộc | Hoàn thành |
| F1 | Đếm giờ sử dụng thực với sai số ≤ ±30 giây mỗi giờ; chống chỉnh đồng hồ | Bắt buộc | Hoàn thành |
| F1 | Ngân sách theo nhóm ứng dụng | Nên có | Hoàn thành |
| F2 | Chặn ứng dụng theo tên và SHA-256; SafeSearch | Bắt buộc | Hoàn thành |
| F2 | DNS proxy chặn cả miền con đạt ≥ 95% | Bắt buộc | Hoàn thành |
| F2 | 6 nhóm phân loại, ≥ 200 mục | Bắt buộc | Đạt, 267 mục |
| F2 | Xử lý DNS-over-HTTPS (DoH); trẻ không đổi được DNS | Nên có | Hoàn thành, trừ DoH gọi thẳng bằng IP |
| F3 | Sự kiện 7 trường; biểu đồ, top 10, "Hôm nay em đã dùng gì?" | Bắt buộc | Hoàn thành |
| F3 | Giữ 90 ngày, xóa dữ liệu ở cả hai bên | Bắt buộc | Đạt |
| F3 | `PRIVACY.md` dạng bảng và bản dành cho trẻ | Bắt buộc | Hoàn thành |
| F3 | Xuất báo cáo CSV | Nên có | Hoàn thành |
| F4 | 1 phụ huynh : n trẻ : m thiết bị; quy tắc có phiên bản, chữ ký HMAC; nhật ký có IP, giá trị cũ và mới | Bắt buộc | Hoàn thành |
| F4 | Áp quy tắc trong 60 giây, lệnh khẩn trong 5 giây | Bắt buộc | Đạt |
| F5 | Argon2id, khóa 5 lần sai, CSRF, TLS 1.2+, pinning CA, token 15 phút, AES-GCM, phân quyền | Tối thiểu | Hoàn thành |
| F5 | Trẻ dùng tài khoản thường; STRIDE ≥ 8 mối đe dọa; không có chế độ ẩn | Tối thiểu | Hoàn thành |

### 2.2. Kiến trúc hệ thống

Hệ thống theo mô hình client-server, gồm ba thành phần (Hình 2.1).

![Hình 2.1. Kiến trúc tổng thể của BeDuyAI](hinh/h2_1_kien_truc.png)

*Hình 2.1. Kiến trúc tổng thể của BeDuyAI*

1. Máy chủ (`server/main.py`) dùng FastAPI, Uvicorn và SQLite. Máy chủ lưu dữ liệu, xác thực người dùng và agent, ký quy tắc và lệnh bằng HMAC-SHA256, mã hóa một phần nhật ký bằng AES-GCM, tổng hợp báo cáo và phục vụ các tệp của trang web.
2. Giao diện web (`dashboard/`) viết bằng HTML, CSS và JavaScript thuần, dùng được trên máy tính và điện thoại. Trình duyệt gọi máy chủ qua REST API với cookie phiên `HttpOnly` và mã chống CSRF.
3. Agent trên Windows (`agent/`) gồm một Windows Service và một giao diện khay hệ thống. Service đếm giờ, chặn ứng dụng, chạy DNS proxy, đồng bộ quy tắc và giữ hàng đợi sự kiện khi mất mạng; giao diện khay hiển thị trạng thái cho trẻ.

Agent luôn là bên mở kết nối tới máy chủ qua HTTPS và WSS. Máy của trẻ thường nằm sau NAT, không có địa chỉ IP công cộng, có thể tắt hoặc đổi mạng bất cứ lúc nào. Nếu máy chủ gọi vào, máy của trẻ phải mở cổng, khó cấu hình và dễ bị tấn công hơn. Bảng 2.2 liệt kê từng kết nối.

*Bảng 2.2. Giao thức, tầng và cổng*

| Kết nối | Giao thức | Tầng | Cổng mặc định | Mục đích |
|---|---|---|---|---|
| Web ↔ Máy chủ | HTTPS, cookie, mã CSRF | Ứng dụng, trên TCP (TLS 1.2+) | `8000` (lab) / `8443` (HTTPS) | Đăng nhập, sửa quy tắc, xem báo cáo |
| Agent ↔ Máy chủ (đồng bộ) | HTTPS, Bearer token | Ứng dụng, trên TCP (TLS 1.2+) | `8000` / `8443` | Lấy quy tắc, gửi sự kiện |
| Agent ↔ Máy chủ (lệnh khẩn) | WebSocket (`wss://`) | Ứng dụng, trên TCP (TLS 1.2+) | `8000` / `8443` | Đẩy lệnh khẩn dưới 5 giây |
| Trình duyệt ↔ DNS proxy | DNS (UDP) | Ứng dụng, trên UDP | `127.0.0.1:53` | Chặn tên miền, bật SafeSearch |
| Service ↔ Tray UI | HTTP cục bộ kèm token | Ứng dụng, trên TCP | `127.0.0.1:47800` | Đồng hồ, cảnh báo, xin thêm giờ |

So với gợi ý của đề, nhóm dùng thẳng thư viện chuẩn `sqlite3` thay cho SQLAlchemy. Lựa chọn này giảm số thư viện phải cài và cho phép kiểm soát trực tiếp các câu lệnh cần tính nguyên tử, như khi ghép đôi và khi chống trùng sự kiện.

### 2.3. Mô hình dữ liệu
Dữ liệu trên máy chủ nằm trong một tệp SQLite gồm 12 bảng, bật chế độ WAL để thao tác đọc không chặn thao tác ghi (Bảng 2.3, Hình 2.2). Hình 2.2 lược bớt hai bảng đếm lần đăng nhập sai. Do không dùng ORM, nhóm tự viết các lệnh `ALTER TABLE` khi thêm cột; máy chủ chạy các lệnh này lúc khởi động và bỏ qua cột đã có.

*Bảng 2.3. Các bảng dữ liệu*

| Bảng | Nội dung |
|---|---|
| `users` | Email, mật khẩu đã băm, vai trò, phụ huynh quản lý |
| `sessions` | Phiên đăng nhập, hạn 12 giờ, kèm mã CSRF |
| `devices` | Phụ huynh, trẻ, lần cuối trực tuyến, phiên bản quy tắc |
| `policies` | Hạn mức, lịch 7×48, tên miền, ứng dụng, số phiên bản |
| `pairing_codes` | Mã ghép đôi đã băm, hạn 10 phút, đã dùng hay chưa |
| `device_tokens` | Token đã băm, loại, hạn, đã thu hồi hay chưa |
| `commands` | Lệnh khẩn và trạng thái của từng lệnh |
| `events` | Sự kiện 7 trường theo đề, mã băm chống trùng |
| `usage_daily` | Số giây đã dùng của mỗi thiết bị trong mỗi ngày |
| `audit_log` | Nhật ký thay đổi, có địa chỉ IP, giá trị cũ và mới |
| `login_failures`, `login_attempts` | Số lần đăng nhập sai theo email và theo IP |

![Hình 2.2. Mô hình dữ liệu của máy chủ](hinh/h2_2_mo_hinh_du_lieu.png)

*Hình 2.2. Mô hình dữ liệu của máy chủ*

#### 2.3.1. Quan hệ 1 phụ huynh, n trẻ, m thiết bị

Tài khoản của trẻ là một dòng trong `users`, trỏ về phụ huynh qua `parent_id`. Mỗi thiết bị có `owner_id` là phụ huynh và `child_id` là trẻ sử dụng; thiết bị chưa gắn với trẻ nào được coi là máy dùng chung. Trẻ chỉ xem được thiết bị của mình và máy dùng chung.

Máy chủ tự ghi `child_id` của sự kiện theo thiết bị đã gắn và bỏ qua giá trị do agent gửi lên, vì dữ liệu trên máy của trẻ có thể bị sửa. Quy tắc gắn với tài khoản phụ huynh, nên mọi thiết bị trong gia đình dùng chung một bộ quy tắc (mục 5.4).

#### 2.3.2. Xác định thời gian đã sử dụng

Ở bản đầu, nhóm cộng thời lượng của các sự kiện đóng ứng dụng. Cách này đếm trùng khi trẻ mở nhiều ứng dụng cùng lúc. Bản hiện tại lấy số giây từ bộ đếm hạn mức của agent, gửi kèm mỗi nhịp tim. Bộ đếm chỉ tăng trong một ngày, nên máy chủ chỉ ghi nhận giá trị lớn hơn giá trị đang lưu.

## CHƯƠNG 3. GIAO THỨC VÀ XÂY DỰNG HỆ THỐNG

### 3.1. Vòng đời và giao thức
Vòng đời của một thiết bị gồm ghép đôi, dùng và đổi token, đồng bộ quy tắc, nhận lệnh khẩn, và gửi bù sự kiện sau khi mất kết nối (Hình 3.1).

![Hình 3.1. Trình tự kết nối giữa web, máy chủ và agent](hinh/h3_1_trinh_tu_ket_noi.png)

*Hình 3.1. Trình tự kết nối giữa web, máy chủ và agent*

#### 3.1.1. Ghép đôi

1. Phụ huynh tạo mã trên web. Máy chủ sinh mã 8 ký tự bằng bộ sinh ngẫu nhiên an toàn, bỏ các ký tự dễ nhầm O, 0, I và 1. Mã có hiệu lực 10 phút.
2. Phụ huynh nhập mã trên máy của trẻ. Agent gửi `POST /enroll` gồm mã và tên thiết bị (`device_id`).
3. Máy chủ kiểm tra mã, gắn thiết bị với tài khoản phụ huynh và trả về cặp token.

Mỗi mã chỉ dùng được một lần. Máy chủ kiểm tra và đánh dấu mã trong cùng một câu lệnh, nên nếu hai thiết bị gửi một mã cùng lúc, chỉ một thiết bị được chấp nhận:

```
UPDATE pairing_codes SET used = 1
WHERE code_hash = ? AND used = 0 AND expires_at > ?
```

Cơ sở dữ liệu chỉ lưu mã băm SHA-256 của mã ghép đôi. Để chống dò mã, một địa chỉ IP nhập sai 20 lần trong 15 phút sẽ bị chặn.

Khi ghép đôi, hệ thống ghi nhận sự đồng ý của phụ huynh, người đại diện của trẻ theo Điều 24 Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15. Đề dẫn Nghị định 13/2023/NĐ-CP, đã được thay bằng Nghị định 356/2025/NĐ-CP từ ngày 01/01/2026. Chỉ người đăng nhập được tài khoản phụ huynh mới tạo được mã, và nhật ký lưu thời điểm ghép.

Về device fingerprint mà đề nhắc tới, bản hiện tại định danh thiết bị bằng tên trong `config.json` và trả lỗi 409 nếu tên đã tồn tại; agent chưa thu thập đặc điểm phần cứng.

#### 3.1.2. Token của thiết bị

Access token có hạn 15 phút, đi kèm mọi yêu cầu trong tiêu đề `Authorization: Bearer`. Refresh token có hạn 30 ngày, dùng một lần để xin cặp token mới. Khi phụ huynh gỡ thiết bị, máy chủ thu hồi mọi token của thiết bị đó và đóng kết nối đang mở.

#### 3.1.3. Nhịp tim và quy tắc

Cứ 60 giây, agent gọi `GET /agent/policy`, gửi kèm phiên bản quy tắc đang áp dụng và số giây đã dùng trong ngày. Máy chủ dùng yêu cầu này để cập nhật trạng thái trực tuyến, rồi trả về quy tắc kèm chữ ký. Ví dụ dưới đây đã lược bớt trường:

```
{"policy": {"policy_version": 7,
  "quota_minutes": {"weekday": 90, "weekend": 150},
  "extra_blocked_domains": ["example.com"], "safesearch": true},
 "signature": "9f2c..."}
```

Chữ ký là HMAC-SHA256 tính trên toàn bộ phần `policy`. Để hai bên tạo ra cùng một chuỗi byte, JSON được chuẩn hóa: khóa sắp theo bảng chữ cái, không có khoảng trắng, mã hóa UTF-8. Agent tính lại chữ ký và giữ quy tắc cũ nếu kết quả không khớp. Agent cũng bỏ qua quy tắc có phiên bản nhỏ hơn bản đang dùng, để chống việc phát lại một quy tắc cũ có giới hạn lỏng hơn.

Khác với đề, nhóm gộp nhịp tim và việc lấy quy tắc vào một yêu cầu. Quy tắc chỉ dài từ vài trăm byte tới vài kilobyte, nên chi phí gửi lại mỗi phút nhỏ.

#### 3.1.4. Lệnh khẩn qua WebSocket

Chu kỳ 60 giây không đáp ứng được yêu cầu 5 giây của lệnh khẩn, nên agent duy trì thêm một kết nối WebSocket tới `/ws/agent`, xác thực bằng access token khi bắt tay. Máy chủ đẩy lệnh xuống ngay khi có; lệnh được ký HMAC như quy tắc.

*Bảng 3.1. Các lệnh khẩn*

| Lệnh | Tác dụng trên máy của trẻ |
|---|---|
| `lock_now` | Khóa máy |
| `add_time` | Cộng 1 đến 240 phút và mở khóa nếu đang khóa |
| `wipe_data` | Xóa sự kiện và nhật ký DNS trong bộ đệm của agent |

Máy chủ ghi lệnh vào bảng `commands` trước khi gửi. Lệnh lần lượt qua các trạng thái chờ gửi, đã gửi, đang xử lý và kết thúc ở đã thực hiện hoặc lỗi (Hình 3.2); trạng thái kết thúc không thay đổi nữa. Nếu thiết bị đang tắt, lệnh nằm ở trạng thái chờ và được gửi khi agent nối lại.

![Hình 3.2. Các trạng thái của một lệnh khẩn](hinh/h3_2_trang_thai_lenh.png)

*Hình 3.2. Các trạng thái của một lệnh khẩn*

Cơ chế gửi bù có thể khiến một lệnh tới agent hai lần, chẳng hạn khi agent đã cộng giờ nhưng mất mạng trước lúc xác nhận. Vì vậy, mỗi lệnh có `command_id` riêng và agent lưu các mã đã xử lý; gặp lại mã cũ, agent chỉ gửi xác nhận. Nút Mở khóa trên web gửi lệnh cộng 1 phút, vì agent mở khóa khi được cộng giờ.

#### 3.1.5. Ngoại tuyến và gửi bù sự kiện

Khi mất kết nối, agent áp dụng quy tắc đã lưu, tiếp tục chặn và đếm giờ. Sự kiện được giữ trong hàng đợi SQLite trên máy của trẻ. Khi có kết nối, agent gửi `POST /agent/events` theo lô tối đa 100 sự kiện.

Mỗi sự kiện mang một `event_id` ngẫu nhiên sinh lúc sự kiện xảy ra. Máy chủ lưu mã băm SHA-256 của tên thiết bị ghép với `event_id` và đặt ràng buộc duy nhất trên cột này, nên một lô gửi lại nhiều lần vẫn chỉ tạo một dòng cho mỗi sự kiện. Trong phép thử ngày 04/12, trẻ xin thêm giờ khi máy chủ đang tắt; 37 giây sau khi máy chủ chạy lại, cơ sở dữ liệu có đúng một dòng cho yêu cầu này.

Khi phụ huynh xóa dữ liệu lúc máy của trẻ đang tắt, sự kiện cũ trong hàng đợi có thể được gửi lên sau đó. Máy chủ bỏ mọi sự kiện có thời điểm trước lúc xóa cho tới khi agent xác nhận đã xóa xong. Thời điểm này lấy theo giờ của máy trẻ, nên nếu đồng hồ máy chạy nhanh, một số sự kiện cũ có thể còn sót.

#### 3.1.6. Mất kết nối kéo dài

Nhóm chọn fail-closed: quy tắc đã lưu có hiệu lực cho tới khi agent nhận được bản mới và không hết hạn sau N ngày. Với fail-open, trẻ chỉ cần ngắt mạng đủ lâu là thoát mọi giới hạn. Đổi lại, khi máy chủ gặp sự cố, phụ huynh không cộng giờ từ xa được. Bảng 3.2 trình bày cách agent xử lý các mã lỗi của máy chủ.

*Bảng 3.2. Mã lỗi và cách agent xử lý*

| Mã | Nguyên nhân | Xử lý của agent |
|---|---|---|
| 400 | Mã ghép đôi sai hoặc hết hạn | Yêu cầu nhập mã mới |
| 401 | Access token hết hạn, bị thu hồi | Đổi token; vẫn lỗi thì giữ quy tắc cũ, chờ ghép lại |
| 403 | Token của thiết bị khác | Không dùng dữ liệu, ghi nhật ký |
| 409 | Tên thiết bị đã được đăng ký | Người cài đặt đổi tên trong cấu hình |
| 422 | Dữ liệu sai định dạng | Chỉ bỏ sự kiện sai trong lô |
| 429 | Thử sai quá nhiều lần | Chờ 15 phút |

### 3.2. Máy chủ
Máy chủ viết bằng FastAPI, chạy trên Uvicorn, vừa cung cấp API vừa phục vụ các tệp của trang web. Web và API có cùng nguồn gốc (origin) nên hệ thống không phải mở CORS. Bảng 3.3 chia các đường dẫn theo đối tượng sử dụng.

*Bảng 3.3. Các nhóm đường dẫn*

| Đối tượng | Xác thực | Đường dẫn chính |
|---|---|---|
| Phụ huynh | Cookie, mã CSRF | `/policy`, `/devices`, `/pairing-codes`, `/devices/{id}/commands`, `/reports/summary`, `/reports/export.csv`, `/audit`, `/child-accounts` |
| Trẻ | Cookie, chỉ đọc | `/child/today`, `/child/audit` |
| Quản trị | Cookie phiên | `/admin/overview`, chỉ trả số liệu tổng hợp |
| Agent | Access token | `/agent/policy`, `/agent/events`, `/ws/agent` |
| Công khai | Không | `/register`, `/login`, `/enroll`, `/token/refresh` |

#### 3.2.1. Kiểm tra dữ liệu đầu vào

Mỗi đường dẫn khai báo kiểu dữ liệu bằng Pydantic. Số phút phải nằm trong khoảng 0 đến 1440, lịch tuần phải có đúng 7 ngày với 48 ô mỗi ngày, và loại sự kiện phải thuộc 9 loại của đề. Dữ liệu sai bị trả lỗi 422 trước khi vào phần xử lý. Khi lưu quy tắc, trường không được gửi lên giữ nguyên giá trị cũ.

#### 3.2.2. Định tuyến lệnh tới thiết bị

Máy chủ giữ trong bộ nhớ ánh xạ giữa tên thiết bị và kết nối WebSocket đang mở. Khi phụ huynh gửi lệnh, máy chủ kiểm tra quyền sở hữu, ghi lệnh vào bảng rồi gửi nếu thiết bị đang kết nối. Phản hồi cho web cho biết lệnh đã gửi hay còn chờ.

Ngày 28/12, nhóm đo 30 lệnh cộng giờ từ máy Mac tới máy Windows qua Wi-Fi và HTTPS, tính từ lúc máy chủ nhận lệnh tới lúc agent xác nhận. Cả 30 lệnh thành công, với p50 là 135 ms và p95 là 286 ms. Một lệnh mất 2,3 giây chưa rõ nguyên nhân, nhưng vẫn dưới ngưỡng 5 giây.

Phép đo trước đó trên cùng một máy cho p50 là 1,06 giây và p95 là 1,10 giây. Giá trị này lớn hơn vì tính tới lúc trạng thái chuyển sang khóa, gồm cả chu kỳ kiểm tra gần 1 giây của agent.

#### 3.2.3. Báo cáo

Báo cáo gồm số phút theo ngày và theo tuần, 10 ứng dụng và 10 tên miền dùng nhiều nhất, số lần bị chặn và các yêu cầu xin thêm giờ. Danh sách ứng dụng và tên miền tính cả hoạt động chạy nền. Thời gian được lưu theo UTC và gom theo ngày Việt Nam.

Phụ huynh tải được báo cáo dạng CSV. Để Excel không thực thi công thức giấu trong tên ứng dụng, máy chủ thêm dấu nháy trước mọi ô bắt đầu bằng `=`, `+`, `-` hoặc `@`.

#### 3.2.4. Tự xóa sau 90 ngày

Một tác vụ nền chạy khi máy chủ khởi động và lặp lại mỗi 6 giờ để xóa sự kiện, nhật ký, số giờ sử dụng và lệnh cũ hơn 90 ngày, cùng các phiên, mã ghép đôi và token đã hết hạn.

### 3.3. Agent trên Windows
Agent chạy trên máy của trẻ, viết bằng Python trong thư mục `agent/`, có nhiệm vụ đếm thời gian sử dụng, đóng ứng dụng bị chặn và lọc tên miền. Mỗi quy tắc mới được kiểm tra chữ ký, áp dụng rồi lưu vào SQLite để dùng khi mất mạng.

#### 3.3.1. Service và giao diện khay

Agent gồm hai chương trình. `agent_service.py` là một Windows Service, tự khởi động cùng máy và chạy bằng tài khoản SYSTEM, tài khoản thường không dừng được. `tray_ui.py` là biểu tượng mặt trời ở khay hệ thống, chạy trong phiên đăng nhập của trẻ với quyền của trẻ.

Agent phải tách đôi vì Windows cô lập service trong phiên 0, nơi không có màn hình cho người dùng. Service chặn và đếm giờ; Tray UI hiển thị thông tin, khóa màn hình và báo cho service thời gian không có thao tác chuột, bàn phím. Nhóm cài service trên một máy Windows 10 ngày 28/12 và thử tiếp bằng tài khoản trẻ riêng ngày 29/12 (mục 4.1.5).

Hai chương trình trao đổi qua HTTP tại `127.0.0.1:47800`. Gói tin tới địa chỉ loopback này không đi ra card mạng, nên máy khác trong LAN không truy cập được. Cứ 2 giây, Tray UI gửi `GET /status` kèm thời gian không thao tác và số hiệu tiến trình của cửa sổ đang ở phía trước, rồi nhận về trạng thái, thời gian còn lại và thông báo mới. Khi trẻ xin thêm giờ, Tray UI gửi `POST /unlock-request`.

Mỗi yêu cầu phải kèm một token ngẫu nhiên 128 bit, được service tạo lại ở mỗi lần khởi động và ghi vào tệp `local_token`. JavaScript trên một trang web lạ có thể gửi yêu cầu tới `127.0.0.1` nhưng không đọc được tệp này, nên bị từ chối với mã 403. Tài khoản của trẻ vẫn đọc được tệp, vì Tray UI chạy bằng tài khoản đó; rủi ro này được phân tích ở mục 4.2.

Nếu Tray UI không phản hồi quá 15 giây, service coi như chương trình đã bị tắt và xử lý như sau:

- Ngừng ghi các trang web và ứng dụng trẻ dùng, vì đề không cho phép theo dõi ẩn.
- Tiếp tục chặn và đếm giờ, để việc tắt biểu tượng không trở thành cách vượt quy tắc.
- Mở lại Tray UI. Nếu máy đang ở trạng thái khóa, service gọi lệnh khóa Windows. Trên máy thử, Tray UI được mở lại sau 16 giây; nhánh khóa Windows mới qua kiểm thử tự động.

Cửa sổ của biểu tượng cho biết thời gian đã dùng, còn lại, mục vừa bị chặn kèm lý do và tình trạng kết nối (Hình 3.3).

#### 3.3.2. Đếm giờ (`quota_manager.py`)

Vì giờ hệ thống có thể bị chỉnh, agent đo thời gian bằng đồng hồ đơn điệu (monotonic clock), loại đồng hồ chỉ tăng và không phụ thuộc vào giờ Windows. Mỗi giây, agent cộng khoảng thời gian vừa trôi qua vào bộ đếm, tối đa 5 giây mỗi lần, nên thời gian máy ngủ không bị tính.

Ngày, thứ và ô lịch hiện tại được xác định theo giờ máy chủ. Agent lấy mốc từ tiêu đề `Date` trong phản hồi HTTP của mỗi nhịp tim, rồi tính tiếp bằng đồng hồ đơn điệu. Bộ đếm về 0 khi sang ngày mới theo giờ này, nên chỉnh đồng hồ Windows tới hoặc lùi không làm tăng hạn mức. Khi giờ Windows lệch quá 5 phút, agent ghi cảnh báo và báo cho trẻ. Nếu chưa có mạng lúc khởi động, agent tạm dùng giờ Windows.

Agent ngừng cộng giờ khi không có thao tác chuột hoặc bàn phím từ 5 phút trở lên. Năm phút đầu vẫn được tính. Bộ đếm được lưu xuống SQLite mỗi 30 giây và khi agent dừng bình thường. Nếu tiến trình bị tắt đột ngột, phần chưa lưu sẽ mất; trong lần thử ngày 28/12, phần này khoảng 4 giây.

Phụ huynh còn đặt được giới hạn riêng cho ba nhóm ứng dụng: học tập, trò chơi và giải trí (`group_budget.py`). Bộ đếm của mỗi nhóm chỉ chạy khi cửa sổ thuộc nhóm đó đang ở phía trước. Khi một nhóm hết giờ, agent chỉ đóng ứng dụng của nhóm đó. Nhóm không có giới hạn riêng vẫn được tính vào tổng thời gian trong ngày.

![Hình 3.3. Cửa sổ của trẻ có giờ theo nhóm, và lúc trò chơi hết giờ](hinh/h3_3_hai.png)

*Hình 3.3. Cửa sổ của trẻ có giờ theo nhóm, và lúc trò chơi hết giờ*

Bảng 3.4 tóm tắt phản ứng của agent khi trẻ sắp hết giờ hoặc đã hết giờ. Ở trạng thái khóa, Tray UI gọi hàm `LockWorkStation` để đưa máy về màn hình khóa. Nếu trẻ đăng nhập lại, máy bị khóa tiếp sau khoảng 2 giây.

*Bảng 3.4. Phản ứng của agent theo tình huống*

| Tình huống | Phản ứng của agent |
|---|---|
| Còn 10, 5, 1 phút | Hiện thông báo nhắc giờ |
| Hết giờ trong ngày | Cho 60 giây ân hạn để trẻ lưu bài, rồi khóa |
| Ngoài khung giờ của lịch | Khóa ngay, không ân hạn |
| Phụ huynh khóa từ xa | Khóa tới khi được cộng giờ hoặc sang ngày mới |

#### 3.3.3. Chặn ứng dụng (`app_monitor.py`)

Mỗi 2 giây, agent quét các tiến trình trong phiên của trẻ. Một luật chặn gồm tên tệp và có thể kèm mã SHA-256 tính từ toàn bộ nội dung tệp; chỉ cần khớp một trong hai, agent sẽ đóng ứng dụng. Hai tiêu chí bổ sung cho nhau: khi trẻ đổi tên `game.exe` thành `hoc_bai.exe`, nội dung không đổi nên mã băm vẫn khớp; khi trò chơi cập nhật phiên bản, mã băm thay đổi nhưng tên tệp thường giữ nguyên.

Tính SHA-256 đòi hỏi đọc toàn bộ tệp, nên agent lưu kết quả và chỉ tính lại khi kích thước hoặc thời điểm sửa đổi thay đổi. Agent bỏ qua mọi tệp trong `C:\Windows`.

Sau khi đóng ứng dụng, agent hiển thị thông báo kèm lý do (Hình 3.4). Nếu ứng dụng được nhận ra bằng SHA-256, thông báo nêu rõ tệp đã bị đổi tên.

![Hình 3.4. Thông báo khi ứng dụng bị chặn dù đã đổi tên](hinh/h3_4_thong_bao.png)

*Hình 3.4. Thông báo khi ứng dụng bị chặn dù đã đổi tên*

#### 3.3.4. DNS proxy (`dns_proxy.py`)

Khi cài agent, DNS của card mạng được đặt thành `127.0.0.1`, nên mọi truy vấn đi tới proxy của agent ở cổng UDP 53. Proxy đọc tên miền trong gói tin và xử lý theo một trong ba cách:

1. Miền bị chặn: trả lời NXDOMAIN (tên miền không tồn tại), trình duyệt không có địa chỉ IP để mở trang.
2. Miền của Google, YouTube và Bing: chuyển sang máy chủ có bật SafeSearch.
3. Các miền còn lại: chuyển tiếp truy vấn tới `8.8.8.8` và trả kết quả về.

Để chặn cả miền con, proxy bỏ dần từng nhãn bên trái của tên miền rồi tra lại; với `a.b.facebook.com`, proxy tra tiếp `b.facebook.com` và `facebook.com`. Nhờ so khớp theo nhãn, luật `facebook.com` không ảnh hưởng tới `notfacebook.com`.

Tên miền được xếp vào sáu nhóm theo đề (Bảng 3.5). Bảng phân loại có 267 mục, trong đó 232 mục bị chặn mặc định với trẻ từ 6 đến 11 tuổi.

*Bảng 3.5. Sáu nhóm phân loại và chính sách mặc định*

| Nhóm | Gồm | Số mục | Mặc định |
|---|---|---|---|
| Giáo dục | Trang học tập, mọi miền `.edu.vn` | 35 | Mở |
| Giải trí | Phim, video, nhạc | 35 | Chặn |
| Mạng xã hội | Mạng xã hội, nhắn tin | 42 | Chặn |
| Trò chơi | Trò chơi trực tuyến | 40 | Chặn |
| Không phù hợp | Người lớn, cờ bạc, mua sắm | 115 | Chặn |
| Chưa phân loại | Mọi miền còn lại | - | Mở |

Phụ huynh bật, tắt từng danh sách trên web và thêm được miền riêng. Đề không cho nộp kèm tên miền người lớn thật, nên danh sách này trong bản nộp chỉ có miền mô phỏng dạng `nguoi-lon01.example`; cách nạp danh sách thật được ghi trong `agent/README.md`. Ngoài sáu nhóm, agent luôn chặn 46 miền của máy chủ DNS-over-HTTPS, web proxy và VPN.

SafeSearch được cưỡng chế bằng bản ghi CNAME. Khi máy hỏi `www.google.com`, proxy trả lời rằng đây là bí danh của `forcesafesearch.google.com`, và Google lọc kết quả ở phía máy chủ của họ. YouTube và Bing có địa chỉ tương ứng là `restrict.youtube.com` và `strict.bing.com`.

TTL là số giây máy được phép lưu một câu trả lời DNS. Với TTL gốc 5 phút, một trang vừa bị chặn vẫn mở được trong 5 phút. Vì vậy, proxy giới hạn TTL ở 30 giây và agent xóa bộ nhớ đệm DNS của Windows mỗi khi nhận quy tắc mới.

Truy vấn DNS chỉ chứa tên miền, nên agent không biết trẻ xem nội dung gì và không chặn riêng được một video.

### 3.4. Giao diện web (`dashboard/`)
Giao diện web viết bằng HTML5, CSS3 và JavaScript thuần, không cần bước build. Bố cục thay đổi theo ba mốc chiều rộng 950, 760 và 480 px để dùng được trên điện thoại (Bảng 3.6).

*Bảng 3.6. Các trang của giao diện web*

| Trang | Chức năng | API chính |
|---|---|---|
| Tổng quan | Thời gian đã dùng, còn lại, biểu đồ, yêu cầu đang chờ; các nút Khóa ngay, Mở khóa, +15 phút | `POST /devices/{id}/commands` |
| Hồ sơ và thiết bị | Tạo mã ghép đôi, xem trạng thái, gắn và gỡ thiết bị, quản lý tài khoản của trẻ | `/pairing-codes`, `/devices/{id}`, `/child-accounts` |
| Thời gian và lịch tuần | Hạn mức ngày thường, cuối tuần và lịch 7×48 ô | `GET/PUT /policy` |
| Ứng dụng, Lọc website | Ứng dụng bị chặn, giờ theo nhóm, 6 nhóm phân loại, SafeSearch, tên miền tự thêm | `GET/PUT /policy` |
| Yêu cầu | Lời xin thêm giờ của trẻ và nút duyệt | `GET /events` |
| Báo cáo | Số liệu theo 1, 7 và 35 ngày, top 10, chi tiết sự kiện, xuất CSV | `/reports/summary`, `/reports/export.csv` |
| Nhật ký, Quyền riêng tư | Lịch sử thay đổi; xóa lịch sử hoặc tài khoản sau khi nhập `XAC NHAN` | `GET /audit`, `DELETE /events`, `DELETE /me` |
| Góc của con | "Hôm nay em đã dùng gì?", các lần đổi quy tắc, phần mềm làm gì | `/child/today`, `/child/audit` |

Mọi yêu cầu đi qua hàm `api()` trong `app.js`. Hàm này gửi kèm cookie phiên và tiêu đề `X-CSRF-Token`. Giao diện báo riêng từng lỗi 401, 403, 409, 422, 429 và lỗi mất kết nối. Mọi chuỗi do người dùng hoặc agent cung cấp đều qua hàm `esc()` trước khi hiển thị để chống XSS.

Hình 3.5 và 3.6 được chụp ngày 28/12 với dữ liệu từ máy Windows thử nghiệm.

![Hình 3.5. Trang Tổng quan và trang Báo cáo của phụ huynh](hinh/h3_5_hai.png)

*Hình 3.5. Trang Tổng quan và trang Báo cáo của phụ huynh*

![Hình 3.6. Góc của con, và trang của phụ huynh trên điện thoại](hinh/h3_7_hai.png)

*Hình 3.6. Góc của con, và trang của phụ huynh trên điện thoại*

## CHƯƠNG 4. BẢO MẬT VÀ QUYỀN RIÊNG TƯ

### 4.1. Đáp ứng bảng F5
Các kiểm thử nêu trong Bảng 4.1 nằm ở thư mục `tests/` và `agent/`.

*Bảng 4.1. Đối chiếu yêu cầu F5*

| Hạng mục | Cách thực hiện | Bằng chứng |
|---|---|---|
| Xác thực phụ huynh | Băm Argon2id, mật khẩu từ 10 ký tự. Sai 5 lần: khóa tài khoản 15 phút. Một IP sai 20 lần: chặn 15 phút | Kiểm thử đăng nhập |
| Phiên làm việc | Cookie HttpOnly, SameSite=Lax, Secure khi chạy HTTPS, hạn 12 giờ. Phiên bị xóa khi đăng xuất. Thao tác ghi cần mã CSRF | Kiểm thử đăng xuất và CSRF |
| Kênh truyền | TLS 1.2 trở lên, chứng chỉ do CA của nhóm ký. Agent chỉ tin CA này | `agent/test_tls.py` |
| Định danh thiết bị | Access token 15 phút, refresh token dùng một lần, gắn với tên thiết bị, bị thu hồi khi gỡ thiết bị | Kiểm thử token và gỡ thiết bị |
| Dữ liệu lưu trữ | Nhật ký mã hóa AES-256-GCM địa chỉ IP, giá trị cũ và mới. Token và mã ghép đôi chỉ lưu dạng băm | Kiểm thử mã hóa |
| Phân quyền | Ba vai trò. Mọi truy vấn đều kèm điều kiện chủ sở hữu | Kiểm thử quyền xem thiết bị |
| Đặc quyền cục bộ | Trẻ dùng tài khoản Windows thường, thư mục của agent chỉ SYSTEM và Administrators được ghi | Hình 4.2 |
| Mối đe dọa | Xem mục 4.2 và 4.3 | `THREATMODEL.md` |

#### 4.1.1. Xác thực bằng cookie và token

Trình duyệt tự gửi cookie theo mọi yêu cầu, nên một trang lạ có thể khiến trình duyệt của phụ huynh gửi yêu cầu sửa quy tắc (CSRF). Để chống nguy cơ này, mọi thao tác ghi phải kèm mã CSRF, phát khi đăng nhập, trong tiêu đề `X-CSRF-Token`; trang lạ không đọc được mã này. Agent dùng token trong tiêu đề `Authorization`, không bị gửi tự động, nên không cần mã CSRF.

#### 4.1.2. Vai trò của TLS và HMAC

TLS bảo vệ dữ liệu trên đường truyền và xác thực máy chủ với agent. HMAC bảo vệ nội dung của quy tắc và lệnh: bên giả làm máy chủ không có khóa nên không tạo được chữ ký đúng. Agent kiểm tra chữ ký khi nhận dữ liệu; bản quy tắc trong bộ đệm được bảo vệ bằng quyền thư mục, chỉ SYSTEM và Administrators truy cập được.

Hai lớp này hoạt động độc lập. Ngày 26/12, máy Windows bị nạp sai khóa HMAC: lệnh khóa vẫn tới agent qua HTTPS nhưng bị từ chối với lỗi “chữ ký HMAC sai” (Hình 4.1). Sau khi nạp đúng khóa, lệnh được thực hiện bình thường.

![Hình 4.1. Nhật ký ngày 26/12: agent từ chối lệnh có chữ ký sai](hinh/h4_1_cat.png)

*Hình 4.1. Nhật ký ngày 26/12: agent từ chối lệnh có chữ ký sai*

#### 4.1.3. Ghim CA ở agent

Máy chủ chạy trong mạng nội bộ, nên nhóm lập một CA riêng để ký chứng chỉ. Agent chỉ tin tệp `ca.crt` của CA này và không dùng danh sách CA của Windows; chứng chỉ do CA khác ký, kể cả CA công cộng, đều bị từ chối. Khi máy chủ đổi địa chỉ IP, nhóm chỉ cần ký lại chứng chỉ, không phải cài lại agent. Trình duyệt của phụ huynh hiển thị cảnh báo vì không biết CA này; khi triển khai thật cần chứng chỉ của CA công cộng.

#### 4.1.4. Kiểm soát truy cập theo chủ sở hữu

Để người dùng không truy cập được thiết bị của gia đình khác, mọi truy vấn đều có điều kiện chủ sở hữu, chẳng hạn `WHERE device_id = ? AND owner_id = ?` khi gửi lệnh. Thiết bị của người khác và thiết bị không tồn tại đều trả cùng một lỗi 404, nên kẻ tấn công không dò được tên thiết bị có thật.

#### 4.1.5. Đặc quyền trên máy của trẻ

Agent được cài thành Windows Service trong `C:\Program Files`, nơi tài khoản thường chỉ có quyền đọc. Ngày 29/12, nhóm tạo tài khoản `be-an` không có quyền quản trị và thử mười cách can thiệp, gồm dừng service, tắt tiến trình, sửa tệp `hosts` và đổi DNS. Windows từ chối cả mười (Hình 4.2), và `instagram.com` vẫn bị chặn. Nếu agent bị tắt đột ngột, Windows tự khởi động lại service (5,7 giây trong lần thử ngày 28/12).

![Hình 4.2. Thử can thiệp vào agent bằng tài khoản thường của trẻ](hinh/tre_khong_pha_duoc.png)

*Hình 4.2. Thử can thiệp vào agent bằng tài khoản thường của trẻ*

#### 4.1.6. Điểm yếu còn lại

- Khóa HMAC dùng chung phải lưu trên máy của trẻ; ai đọc được khóa sẽ ký được quy tắc giả. Hướng khắc phục là chữ ký khóa công khai như Ed25519.
- Người có quyền Administrators dừng và gỡ được agent.
- Token chỉ được kiểm tra khi mở WebSocket. Kết nối đang mở vẫn chạy sau khi token hết hạn.
- Nếu mất mạng đúng lúc đổi refresh token, agent có thể không nhận được token mới và phải ghép đôi lại.

### 4.2. Mô hình mối đe dọa
Bảng 4.2 nêu ví dụ cho từng loại; đủ 10 mối đe dọa nằm ở `THREATMODEL.md`.

*Bảng 4.2. Một số mối đe dọa theo STRIDE*

| Loại | Mối đe dọa | Cách chống |
|---|---|---|
| Giả mạo (S) | Máy lạ trong LAN giả làm máy chủ | HTTPS với TLS 1.2 trở lên, agent chỉ tin CA của nhóm |
| Sửa đổi (T) | Sửa quy tắc trên đường truyền | Máy chủ ký HMAC-SHA256, agent từ chối khi chữ ký sai |
| Chối bỏ (R) | Phụ huynh phủ nhận việc đã đổi quy tắc | Nhật ký ghi IP, giá trị cũ và mới |
| Lộ thông tin (I) | Đổi `device_id` để xem dữ liệu của gia đình khác | Mọi truy vấn đều kiểm tra chủ của thiết bị |
| Từ chối dịch vụ (D) | Dò mã ghép đôi liên tục | Mã dùng một lần, hạn 10 phút; một IP sai 20 lần bị chặn 15 phút |
| Leo thang quyền (E) | Trẻ sửa tệp của agent để có quyền SYSTEM | Cài vào `C:\Program Files`, nơi tài khoản thường chỉ được đọc |

#### 4.2.1. Kịch bản 1: trẻ là tác nhân tấn công

Trẻ dùng máy hằng ngày nên có nhiều cơ hội vượt kiểm soát nhất. Biện pháp nền là cho trẻ dùng tài khoản Windows thường, không đổi được giờ hệ thống và DNS. Nhóm đã thử các cách vượt sau (phụ lục M3, M6):

- Chỉnh đồng hồ: khi lùi 3 giờ, bộ đếm vẫn tăng từ 20 lên 72 giây; khi chỉnh sang ngày mai, bộ đếm không về 0 mà tăng từ 85 lên 99 giây.
- Đổi tên ứng dụng bị chặn: agent nhận ra bằng SHA-256 và đóng ứng dụng.
- Sửa tệp `hosts`: vượt được ngày 05/12 trên máy cho mọi tài khoản ghi tệp này; bị từ chối ngày 29/12 trên máy Windows 10 giữ quyền mặc định.
- Dùng DNS-over-HTTPS: vượt được ngày 05/12. Sau khi nhóm chặn các máy chủ này, ngày 29/12 bật DNS bảo mật của Cloudflare trong Chrome không còn mở được Instagram. Máy chủ DoH gọi thẳng bằng IP hoặc ngoài danh sách vẫn vượt được; hướng bổ sung là Windows Filtering Platform.

Một lỗ hổng chưa được vá liên quan tới `local_token`: trẻ đọc được tệp này, nên một chương trình khác có thể tắt Tray UI rồi dùng token để báo rằng máy không có thao tác. Trong phép mô phỏng ngày 28/12, agent ngừng đếm giờ, và khi máy đang khóa, agent không mở lại Tray UI cũng không khóa Windows. Hướng khắc phục là để service tự xác định việc sử dụng máy và tự khóa phiên người dùng.

#### 4.2.2. Kịch bản 2: lạm dụng để giám sát người lớn

Agent có thể bị cài lên máy của vợ, chồng hoặc nhân viên. Để hạn chế, sản phẩm không có chế độ ẩn; khi biểu tượng ở khay hệ thống biến mất quá 15 giây, agent chỉ còn ghi các lần bị chặn. Người bị quản lý xem được dữ liệu về mình và biết ai đã đổi quy tắc. Phần mềm không phân biệt được người dùng máy là trẻ em hay người lớn, và người biết lập trình có thể sửa mã nguồn để bỏ biểu tượng; các trường hợp này chỉ giới hạn được bằng quy định ở mục 1.4.

### 4.3. Quyền riêng tư và chống lạm dụng

Mỗi sự kiện chỉ gồm 7 trường: `ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec` và `policy_id`. Trường `subject` chỉ chứa tên ứng dụng hoặc tên miền. Đặc tả dữ liệu đầy đủ và bản giải thích dành cho trẻ nằm ở `docs/PRIVACY.md`.

Máy chủ tự xóa sự kiện sau 90 ngày, và phụ huynh có thể xóa toàn bộ bất cứ lúc nào. Khi đó, máy chủ xóa bảng `events` và gửi lệnh `wipe_data` cho agent; nếu máy của trẻ đang tắt, lệnh chờ tới lần kết nối sau.

Đề yêu cầu agent tự dừng nếu không hiển thị được biểu tượng. Bản hiện tại chỉ ngừng ghi trang web và ứng dụng đã dùng, vẫn chặn và đếm giờ (mục 3.3.1), để trẻ không thoát được quy tắc bằng cách tắt biểu tượng.

## CHƯƠNG 5. KIỂM THỬ, KẾT QUẢ VÀ HẠN CHẾ

### 5.1. Kiểm thử tự động
Đề yêu cầu tối thiểu 15 kiểm thử đơn vị và 5 kịch bản tích hợp. Ngày 29/12, nhóm chạy phần máy chủ trên máy Mac và phần agent trên máy Windows 10 (Bảng 5.1).

*Bảng 5.1. Các bộ kiểm thử tự động*

| Bộ kiểm thử | Số lượng | Phạm vi | Kết quả |
|---|---|---|---|
| `tests/test_server.py` | 102 | Đăng nhập, phân quyền, ghép đôi, quy tắc, lệnh, báo cáo, xóa dữ liệu | Đạt (Hình 5.1) |
| `tests/test_tich_hop.py` | 5 | Chạy máy chủ thật và gọi qua mạng | Đạt (Hình 5.1) |
| `agent/test_*.py` | 136 | Đếm giờ, lịch, DNS, chứng chỉ, hàng đợi, đồng hồ | Đạt (Hình 5.2) |
| `tests/test_agent_voi_server.py` | 4 | Agent thật nối với máy chủ thật, chỉ chạy trên Windows | Bỏ qua trên máy Mac |

Năm kịch bản tích hợp gồm:

1. Ghép đôi, nhận quy tắc có chữ ký, gửi sự kiện, sau đó phụ huynh và trẻ xem báo cáo.
2. Lệnh khóa tới máy của trẻ trong 5 giây.
3. Máy của trẻ mất mạng và máy chủ khởi động lại; lệnh vẫn tới đúng một lần.
4. Xóa dữ liệu ở cả hai nơi; sự kiện cũ gửi muộn không xuất hiện lại.
5. Chạy qua HTTPS và WSS; client chỉ tin CA khác thì từ chối máy chủ, và máy chủ từ chối TLS 1.1.

![Hình 5.1. Kiểm thử máy chủ và tích hợp: 107 đạt, 1 tệp bỏ qua](hinh/h5_1_29.png)

*Hình 5.1. Kiểm thử máy chủ và tích hợp: 107 đạt, 1 tệp bỏ qua*

![Hình 5.2. Kiểm thử agent trên Windows 10: 136 đạt](hinh/h5_2_pytest_agent_29.png)

*Hình 5.2. Kiểm thử agent trên Windows 10: 136 đạt*

### 5.2. Nghiệm thu quản lý giờ và lọc nội dung

F1 và F2 được đo với agent thật trên Windows 11, Python 3.14.0; các phép thử ngày 28 và 29/12 thực hiện trên máy Windows 10. Số liệu gốc nằm trong `docs/measurements/`.

#### 5.2.1. Quản lý thời gian (F1)

Sai số đếm giờ được đo ngày 04/12 bằng cách chạy agent liên tục khoảng một giờ, chưa ghép đôi với máy chủ, với hạn mức đủ lớn để máy không bị khóa giữa chừng. Script báo `idle=0` qua API nội bộ và so sánh `used_sec` với `time.perf_counter()`. Agent đếm được 3602 giây trong 3602,1 giây, tương ứng sai số -0,1 giây mỗi giờ, so với mức cho phép ±30 giây. Nguồn: [kết quả F1](measurements/f1_quota_20261204-152945.txt) và [CSV](measurements/f1_quota_20261204-152945.csv).

*Bảng 5.2. Kết quả nghiệm thu F1*

| Tiêu chí | Cách kiểm tra và kết quả | Mức kết luận |
|---|---|---|
| Sai số đếm giờ ≤ ±30 giây/giờ | Đo liên tục khoảng một giờ, sai số -0,1 giây/giờ | Đạt trong điều kiện đo |
| Hạn mức ngày, lịch 7×48 | Đạt kiểm thử `test_rules.py`. Ngày 29/12, tắt ô 10:00 thì máy của trẻ khóa sau khoảng 3,4 giây | Đạt |
| Nhắc 10/5/1 phút, ân hạn 60 giây | Ngày 29/12, agent nhắc khi còn 599, 299 và 59 giây, rồi khóa khoảng 61 giây sau khi hết giờ | Đạt |
| Ngân sách theo nhóm ứng dụng | Đặt trò chơi 3 phút, học tập không giới hạn. Trò chơi bị đóng ở giây 181, mở lại thì bị đóng sau 0,9 giây; Word vẫn chạy và có bộ đếm riêng | Đạt |
| Không tính khi máy nghỉ hoặc ngủ | Kiểm thử tự động kiểm tra tín hiệu không thao tác và bước đồng hồ bị gián đoạn | Đạt ở kiểm thử, chưa đo thật |
| Chống đổi giờ Windows | Đo M6 ngày 28/12: lùi 3 giờ, bộ đếm 20 → 72 giây; lùi về hôm qua, 72 → 84 giây; tiến sang ngày mai, 85 → 99 giây. Hạn mức giữ 60 phút | Đạt, dùng máy chủ giả |
| Giữ bộ đếm khi khởi động lại | Ngày 28/12 tắt đột ngột agent rồi bật lại: từ 2466 lên 2515 giây, ước tính hụt khoảng 4 giây | Đạt, một lần thử |

Một lượt đo khác cùng ngày hụt 393 giây vì máy ngủ giữa chừng. Nhóm lưu lại [số liệu](measurements/f1_quota_20261204-203644.txt) của lượt này nhưng không dùng để kết luận. Phép thử đổi giờ chưa bao gồm trường hợp agent khởi động khi mất mạng, lúc chưa có giờ máy chủ; chi tiết ở phụ lục M6. Phép đo nhắc giờ và khóa màn hình trên máy thật mới thực hiện một lần.

#### 5.2.2. Lọc website và ứng dụng (F2)

Phép đo DNS được thực hiện lại ngày 28/12, sau khi danh sách người lớn được thay bằng miền mô phỏng. Tập thử gồm 50 miền cần chặn, có cả miền con, và 20 miền giáo dục làm đối chứng. Đề không kèm tập thử, nên Trí soạn tập này với sự hỗ trợ của AI. Script gửi truy vấn UDP tới proxy và đối chiếu mã trả lời với hành động `block` mà agent ghi nhận, để không tính nhầm miền vốn không tồn tại là chặn thành công. Các cách vượt khác được ghi ở phụ lục M3.

*Bảng 5.3. Kết quả nghiệm thu F2*

| Tiêu chí | Kết quả hoặc bằng chứng | Mức kết luận |
|---|---|---|
| Chặn ≥ 95% tập thử | Chặn 48/50 miền, đạt 96%; chưa chặn `agar.io` và `slither.io` | Đạt trên tập tự soạn |
| Kết quả khi chỉ tính miền thật | Bỏ 7 miền mô phỏng `.example` còn 41/43 miền, đạt 95,3% | Chưa thử trang người lớn thật |
| Không chặn nhầm miền giáo dục | Chặn nhầm 0/20 | Đạt trên tập đối chứng |
| Chặn cả miền con | Có `www.facebook.com`, `m.facebook.com` trong tập đo | Đạt ở mức DNS |
| Phân loại 6 nhóm, ≥ 200 mục | 267 mục theo sáu nhóm của đề (Bảng 3.5); danh sách người lớn là miền mô phỏng | Đạt |
| Nhận ứng dụng đổi tên bằng SHA-256 | Phụ lục M3: đóng tiến trình đã đổi tên, lần quét đầu mất 6,37 giây. Ngày 28/12 thử `game.exe` ba lần: đóng sau 1,0 đến 1,4 giây (Hình 3.4) | Đạt |
| SafeSearch | `nslookup` trả `forcesafesearch.google.com` và `strict.bing.com`. Google không cho tắt lọc (Hình 5.3) | Đạt |
| DNS-over-HTTPS | Bật Cloudflare trong Chrome: agent chặn `chrome.cloudflare-dns.com`, Instagram không mở được | Đạt với nhà cung cấp trong danh sách |

![Hình 5.3. Google khóa SafeSearch khi máy dùng DNS của agent](hinh/safesearch_google.png)

*Hình 5.3. Google khóa SafeSearch khi máy dùng DNS của agent*

### 5.3. Nghiệm thu báo cáo và điều khiển từ xa
F3 và F4 được thử ngày 28 và 29/12, với máy chủ trên Mac và agent trên một máy Windows 10 Pro, kết nối qua Wi-Fi bằng HTTPS và WSS. Trước ngày 26/12, máy Windows này chưa cài Python, Git và BeDuyAI.

*Bảng 5.4. Kết quả nghiệm thu F3 và F4*

| Tiêu chí | Cách thử và kết quả | Mức kết luận |
|---|---|---|
| Lệnh khẩn dưới 5 giây | 30/30 lệnh qua Wi-Fi thành công; p50 là 135 ms, p95 là 286 ms, lâu nhất 2,3 giây. Máy của trẻ khóa khoảng 2,7 giây sau khi bấm trên web (đo một lần) | Đạt |
| Quy tắc mới có tác dụng trong 60 giây | 30/30 mẫu qua Wi-Fi: p50 là 33,0 giây, p95 là 50,3 giây, lâu nhất 52,8 giây | Đạt |
| Từ chối lệnh có chữ ký sai | Agent nạp sai khóa không khóa máy và báo lỗi về web (Hình 4.1) | Đạt |
| Nhật ký có giờ, IP, giá trị cũ và mới | Kiểm thử `test_every_audit_entry_has_ip` và trang Nhật ký | Đạt |
| Báo cáo thời lượng, số lần chặn | Kiểm tra trên dữ liệu máy Windows gửi lên (Hình 3.5) | Đạt |
| Trẻ xem được dữ liệu của mình | Trang “Hôm nay em đã dùng gì?” (Hình 3.6) | Đạt |
| Web dùng được trên điện thoại | Mở trên điện thoại thật (Hình 3.6) | Đạt |
| Xóa dữ liệu ở cả hai nơi | Trước khi xóa, mỗi bên có 762 sự kiện. Sau khi xóa từ web, máy chủ còn 0 và máy của trẻ không còn sự kiện cũ | Đạt trên hai máy |

Ba sự cố của mục M5 cũng được thử trên hai máy này:

- Mất Wi-Fi: agent vẫn chặn. Khi có mạng lại, agent tự kết nối với máy chủ sau khoảng 8 giây ở lần đầu và 17 giây ở lần hai.
- Máy chủ ngừng 2 phút: agent vẫn chặn và kết nối lại khoảng 47 giây sau khi máy chủ được bật lại.
- Agent bị tắt đột ngột: khi chạy dưới dạng service, Windows khởi động lại agent sau 5,7 giây. Khi không dùng service, agent được bật lại bằng tay và bộ đếm tiếp tục từ giá trị cũ.

Trẻ xin thêm giờ một lần khi mất Wi-Fi và một lần khi máy chủ ngừng; sau khi có kết nối, mỗi yêu cầu xuất hiện trên web đúng một lần. Số liệu đầy đủ nằm ở phụ lục M4 và M5.

### 5.4. Hạn chế và hướng phát triển

Giới hạn của từng chức năng theo đề đã được nêu ở các mục 3.3, 4.1.6, 4.2 và 5.2. Các hạn chế ngoài phạm vi đề và hướng phát triển gồm:

- Agent chỉ chạy trên Windows, nên thời gian trẻ dùng điện thoại, máy tính bảng hoặc máy Mac chưa được quản lý. Hướng phát triển là viết agent cho Android và macOS trên giao thức hiện có.
- Mọi thiết bị trong gia đình dùng chung quy tắc, chưa có quy tắc riêng theo trẻ.
- Hệ thống lọc ở mức tên miền nên không phân biệt được từng video trong một trang. Hướng phát triển là tiện ích mở rộng cho trình duyệt.
- Phụ huynh phải mở trang web mới biết trẻ xin thêm giờ. Bản sau có thể gửi thông báo đẩy tới điện thoại.
- Máy chủ được thử trong mạng nội bộ với một thiết bị thật. Để phục vụ nhiều gia đình qua Internet, hệ thống cần chứng chỉ của CA công cộng, phép thử tải và có thể phải thay SQLite.
- Việc cài agent còn dùng dòng lệnh và cần Python. Bản sau cần có bộ cài đồ họa.
- Sản phẩm mới do nhóm tự thử, chưa có gia đình có trẻ từ 6 đến 11 tuổi dùng thực tế. Cần khảo sát xem cách nhắc giờ và giải thích có phù hợp với trẻ không.
- Hệ thống mới ghi nhận sự đồng ý của phụ huynh, chưa có bước ghi nhận sự đồng ý của trẻ, và nhóm chưa đối chiếu toàn bộ sản phẩm với Luật Bảo vệ dữ liệu cá nhân.

## CHƯƠNG 6. PHÂN CÔNG, ĐÓNG GÓP VÀ KHAI BÁO AI

### 6.1. Bảng phân công và tỉ lệ đóng góp

*Bảng 6.1. Phân công và tỉ lệ đóng góp*

| Thành viên | Nhiệm vụ chính | Tỉ lệ (%) |
|---|---|---|
| Lê Khánh Trình | Máy chủ `server/main.py`, mô hình dữ liệu SQLite, API/WebSocket, bảo mật F5, bản đầu của giao diện web, tổng hợp báo cáo, phụ lục M1, đo M4 và M5 trên hai máy, tham gia quay và dựng video demo. | 33,33 |
| Nguyễn Phạm Phước Duy | Phát triển tiếp giao diện web `dashboard/`, nối API, báo cáo, góc của con, `PRIVACY.md`, `AI_USAGE.md`, tham gia quay video demo, viết chương 1, 2.1, 2.2, 3.4, 4.3, 5.1, 5.3, chương 6. | 33,33 |
| Trần Đặng Minh Trí | Agent Windows (`agent/`), DNS proxy, quản lý giờ và ứng dụng, đo M2–M6, `THREATMODEL.md`, tham gia quay video demo. | 33,33 |

Video demo: *[dán link YouTube]*

### 6.2. Khai báo sử dụng AI
Việc sử dụng AI được khai báo trong tệp `NhatKySuDungAI.docx` nộp kèm.

### 6.3. Tài liệu tham khảo
1. P. Mockapetris, “Domain Names: Implementation and Specification”, RFC 1035, 1987.
2. H. Krawczyk và cộng sự, “HMAC: Keyed-Hashing for Message Authentication”, RFC 2104, 1997.
3. T. Dierks, E. Rescorla, “The TLS Protocol Version 1.2”, RFC 5246, 2008.
4. I. Fette, A. Melnikov, “The WebSocket Protocol”, RFC 6455, 2011.
5. P. Hoffman, P. McManus, “DNS Queries over HTTPS (DoH)”, RFC 8484, 2018.
6. A. Biryukov và cộng sự, “Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications”, RFC 9106, 2021.
7. Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15 và Nghị định 356/2025/NĐ-CP.
8. OWASP, Application Security Verification Standard (ASVS).
9. FastAPI, tài liệu chính thức, fastapi.tiangolo.com.
