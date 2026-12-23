# BÁO CÁO ĐỒ ÁN MÔN HỌC MẠNG MÁY TÍNH

**Đề tài:** Xây dựng ứng dụng hỗ trợ quản lý việc sử dụng máy tính của trẻ em — **BeDuyAI**  
*(OpenGuard Kids — "Công cụ đồng hành, không phải phần mềm theo dõi lén")*

* **Trường:** Đại học Khoa học Tự nhiên – ĐHQG TP.HCM (Khoa CNTT)
* **Môn học:** Mạng máy tính
* **Nhóm thực hiện:** Trình – Duy – Trí
* **Kho lưu trữ mã nguồn:** `beduyai`

---

## MỤC LỤC

1. Chương 1: Tổng quan & Đặt vấn đề
2. Chương 2: Kiến trúc hệ thống & Giao thức truyền thông
3. Chương 3: Thiết kế & Hiện thực chi tiết
4. Chương 4: Bảo mật & Quyền riêng tư
5. Chương 5: Kiểm thử & Đánh giá
6. Chương 6: Kết luận, Hạn chế & Phân công đóng góp

---

## CHƯƠNG 1. TỔNG QUAN & ĐẶT VẤN ĐỀ

### 1.1. Bối cảnh và mục tiêu
Trẻ em ngày càng tiếp xúc sớm với máy tính và Internet cho mục đích học tập lẫn giải trí. Tuy nhiên, việc sử dụng quá thời lượng hoặc truy cập các trang web không phù hợp lứa tuổi tiềm ẩn nhiều rủi ro. Thay vì xây dựng một công cụ giám sát bí mật (dễ bị lạm dụng thành *stalkerware*), đồ án hướng tới mô hình **đồng hành minh bạch** giữa phụ huynh và trẻ:
* Phụ huynh thiết lập hạn mức thời gian (ngày thường / cuối tuần), lịch tuần và danh sách tên miền chặn từ xa qua Web Dashboard.
* Trẻ biết rõ thời gian còn lại, lý do bị chặn và có thể xem lại nhật ký thay đổi cũng như màn hình *"Hôm nay em đã dùng gì"*.

### 1.2. Phạm vi sử dụng hợp pháp
Hệ thống chỉ phục vụ mục đích quản lý thiết bị gia đình với sự đồng thuận của phụ huynh (ghi nhận thông qua thao tác ghép đôi thiết bị bằng mã 8 ký tự). Sản phẩm **không có chế độ ẩn**, luôn hiển thị giao diện khay hệ thống (Tray UI) trên máy trẻ và chỉ thu thập tối thiểu dữ liệu (tên ứng dụng, tên miền cấp hai — không lưu URL đầy đủ, không chụp màn hình, không ghi phím bấm).

---

## CHƯƠNG 2. KIẾN TRÚC HỆ THỐNG & GIAO THỨC TRUYỀN THÔNG

### 2.1. Kiến trúc tổng thể (Client – Server)
Hệ thống áp dụng mô hình **Client – Server** thay vì Peer-to-Peer (P2P):
* **Server (`main.py` — FastAPI + Uvicorn + SQLite):** Đóng vai trò trung tâm luôn hoạt động (*always-on*), lắng nghe tại địa chỉ IP và cổng cố định (mặc định `127.0.0.1:8000` hoặc `0.0.0.0:8000` trong LAN).
* **Client 1 — Web Dashboard (`dist/`):** Chạy trên trình duyệt của phụ huynh, tải tài nguyên tĩnh (`index.html`, `styles.css`, `app.js`, `data.js`) và giao tiếp với Server qua REST API (HTTP/JSON).
* **Client 2 — Windows Agent (`agent/`):** Chạy trên máy Windows của trẻ (gồm Windows Service xử lý đếm giờ, chặn ứng dụng, DNS Proxy tại `127.0.0.1:53` và Tray UI cho trẻ). Trình duyệt phụ huynh và máy trẻ **không kết nối trực tiếp** với nhau mà trao đổi gián tiếp qua Server.

*(Chèn hình: `docs/so-do-kien-truc.png`)*

### 2.2. Cách thức trang web hoạt động theo mô hình TCP/IP
Khi phụ huynh truy cập Dashboard và thao tác (đăng nhập, sửa chính sách, xem báo cáo), dữ liệu đi qua 4 tầng:
1. **Tầng Application:** Trình duyệt gửi các **HTTP Request** (`GET /`, `POST /login`, `GET /policy`, `PUT /policy`, `GET /events`...) kèm body JSON. Vì **HTTP là giao thức phi trạng thái (stateless)**, trình duyệt tự động gửi kèm **Cookie `session`** (`credentials: 'same-origin'`) để Server nhận diện phiên đăng nhập. *(Nếu dùng tên miền thay vì IP trực tiếp, trình duyệt dùng DNS — UDP port 53 — để phân giải tên miền thành IP).*
2. **Tầng Transport:** HTTP sử dụng giao thức **TCP** (hướng kết nối, truyền tin cậy, đảm bảo thứ tự và không mất gói). Thông qua **Socket API**, Uvicorn gọi `socket()`, `bind()` vào port `8000`, `listen()`, `accept()`; trình duyệt gọi `connect()` (bắt tay 3 bước SYN / SYN-ACK / ACK) rồi `send()`/`recv()`. Dữ liệu được gắn **TCP Header** (Port nguồn, Port đích `8000`) thành **Segment**.
3. **Tầng Network:** Gắn **IP Header** (IP nguồn, IP đích) thành **Packet** để định tuyến và chuyển tiếp qua Router (hoặc đi qua giao diện loopback `127.0.0.1` nếu chạy trên cùng máy).
4. **Tầng Data Link & Physical:** Gắn **MAC Header** (tra địa chỉ MAC qua ARP trong LAN) và **FCS** thành **Frame**, truyền dưới dạng chuỗi **Bits** qua cáp mạng/Wi-Fi. Tại Server, gói tin được phân rã ngược từ dưới lên và đẩy vào đúng tiến trình FastAPI qua port `8000`.

*(Chèn hình: `docs/so-do-ket-noi.png`)*

### 2.3. Vòng đời giao tiếp giữa Agent và Server
Chi tiết đặc tả được ghi nhận trong `docs/GIAO-TIEP-AGENT.md`:
1. **Ghép đôi (`POST /enroll`):** Phụ huynh tạo mã 8 ký tự trên Web (`POST /pairing-codes`, sống 10 phút, dùng 1 lần). Agent gửi mã kèm `device_id` để nhận cặp **Access Token** (15 phút) và **Refresh Token** (30 ngày, xoay vòng 1 lần).
2. **Nhịp tim & đồng bộ chính sách (`GET /agent/policy`):** Agent hỏi định kỳ mỗi 60 giây kèm header `Authorization: Bearer <access_token>`. Server cập nhật `last_seen`, `applied_version` (quá 90 giây không thấy sẽ báo ngoại tuyến trên Web). Nếu có bản mới, Agent kiểm tra chữ ký **HMAC-SHA256** trước khi áp dụng.
3. **Gửi sự kiện theo lô (`POST /agent/events`):** Agent gom tối đa 100 sự kiện (9 loại `type` theo đề, 7 trường chuẩn + `event_id`) gửi theo lô. Server dùng `event_hash` để chống ghi trùng khi mạng chập chờn.
4. **Làm mới token (`POST /token/refresh`):** Khi nhận `401`, Agent dùng Refresh Token đổi cặp token mới; Refresh Token cũ bị thu hồi ngay lập tức (`revoked = 1`).

---

## CHƯƠNG 3. THIẾT KẾ & HIỆN THỰC CHI TIẾT

### 3.1. Máy chủ & Cơ sở dữ liệu (Phụ trách: Trình)
* **Công nghệ:** Python, FastAPI, Uvicorn, Pydantic, SQLite (`beduyai.db`).
* **Lược đồ CSDL SQLite (8 bảng chính trong `main.py`):**
  * `users(id, email, password_hash)`
  * `sessions(token, user_id, expires_at)`
  * `devices(device_id, owner_id, last_seen, applied_version)`
  * `policies(owner_id, version, daily_limit_minutes, blocked_domains, weekend_limit_minutes, schedule_json)`
  * `events(id, event_hash, ts, device_id, child_id, type, subject, duration_sec, policy_id)`
  * `audit_log(id, ts, user_id, action, detail)`
  * `pairing_codes(code_hash, owner_id, expires_at, used)`
  * `device_tokens(token_hash, device_id, kind, expires_at, revoked)`
* **Nhóm API chính:**
  * *Phụ huynh (Cookie):* `/register`, `/login`, `/logout`, `/me`, `/policy` (GET/PUT), `/pairing-codes` (POST), `/devices` (GET/POST/DELETE), `/events` (GET/DELETE), `/audit` (GET).
  * *Agent (Bearer Token):* `/enroll`, `/token/refresh`, `/agent/policy`, `/agent/events`, `/heartbeat`.

### 3.2. Giao diện Web Dashboard (Phụ trách: Duy)
* **Công nghệ:** HTML5, CSS3, JavaScript thuần (`dist/index.html`, `dist/styles.css`, `dist/app.js`, `dist/data.js`).
* **Chức năng đã tích hợp với API thật:**
  * Đăng ký, đăng nhập, đăng xuất và duy trì phiên qua Cookie (`credentials: 'same-origin'`).
  * Hiển thị trạng thái trực tuyến/ngoại tuyến của thiết bị (dựa trên ngưỡng 90 giây), tạo mã ghép đôi 8 ký tự kèm bộ đếm ngược 10 phút.
  * Cấu hình hạn mức ngày thường/cuối tuần, lịch tuần 7×48 và danh sách tên miền chặn (`PUT /policy`), tự động tăng `policy_version`.
  * Hiển thị biểu đồ & thống kê từ sự kiện thật (`GET /events`), nhật ký kiểm toán (`GET /audit`), và xử lý thông báo lỗi HTTP (`401`, `403`, `409`, `422`, mất kết nối).
  * Màn hình *"Góc của con"* minh bạch thời gian đã dùng.

*(Nhóm bổ sung: Chèn 2–3 ảnh chụp màn hình Dashboard phụ huynh & Góc của con)*

### 3.3. Agent Windows & Lọc DNS (Phụ trách: Trí)
* **Thành phần trong `agent/`:**
  * `agent_service.py`: Dịch vụ nền giao tiếp với Server, đồng bộ chính sách, kiểm chứng `verify_hmac`.
  * `dns_proxy.py`: DNS Proxy cục bộ lắng nghe truy vấn DNS, kiểm tra danh sách tên miền chặn (`blocked_domains.json`) và trả `NXDOMAIN` nếu bị chặn.
  * `app_monitor.py` & `quota_manager.py`: Theo dõi tiến trình ứng dụng, tính toán thời gian sử dụng thực tế.
  * `local_cache.py` & `offline_handler.py`: Lưu đệm chính sách và hàng đợi sự kiện khi mất kết nối mạng.
  * `tray_ui.py`: Giao diện khay hệ thống hiển thị minh bạch cho trẻ.
  * `websocket_client.py`: Thành phần kết nối WebSocket cho kênh lệnh khẩn.

*(Nhóm bổ sung: Mô tả ngắn luồng hoạt động chi tiết của Service và Tray UI trên Windows)*

---

## CHƯƠNG 4. BẢO MẬT & QUYỀN RIÊNG TƯ

Hệ thống áp dụng các cơ chế bảo mật cốt lõi sau (chi tiết xem tại [PRIVACY.md](file:///c:/Users/ACERR/Desktop/beduyai/docs/PRIVACY.md) và [THREATMODEL.md](file:///c:/Users/ACERR/Desktop/beduyai/docs/THREATMODEL.md)):
* **Bảo vệ mật khẩu:** Băm bằng **Argon2id** kèm salt ngẫu nhiên.
* **Bảo vệ phiên Web:** Cookie `HttpOnly` (chống đọc qua JavaScript/XSS) và `SameSite=Lax` (giảm thiểu CSRF), thời hạn 12 giờ, hủy phiên ở bảng `sessions` khi đăng xuất.
* **Chống IDOR (Phân quyền tầng truy vấn):** Mọi thao tác đọc/xóa thiết bị, sự kiện đều ràng buộc `owner_id = user["id"]` trong SQL; mọi thao tác từ Agent đều kiểm tra `device_id == token_device`.
* **Chống sửa đổi chính sách:** Dùng **HMAC-SHA256** với khóa bí mật `BEDUYAI_POLICY_KEY` trên JSON chuẩn hóa (`sort_keys=True, separators=(",", ":")`).
* **Chống tranh chấp (Race Condition) & Trùng lặp:** Cập nhật nguyên tử `UPDATE pairing_codes SET used = 1 WHERE ... AND used = 0` khi ghép đôi; thu hồi Refresh Token trong 1 câu lệnh SQL; chống trùng sự kiện bằng `event_hash UNIQUE`.

---

## CHƯƠNG 5. KIỂM THỬ & ĐÁNH GIÁ

### 5.1. Kiểm thử tự động Server (`pytest`)
* Bộ kiểm thử [test_basic.py](file:///c:/Users/ACERR/Desktop/beduyai/test_basic.py) kiểm tra toàn bộ luồng: đăng ký/đăng nhập, cookie phiên, phân quyền IDOR (`403`), ghép đôi 1 lần/hết hạn, xoay vòng Refresh Token, chữ ký HMAC-SHA256, gửi lô sự kiện chống trùng và nhịp tim 90 giây.
* Kết quả ghi nhận trong `README.md`: **45 test pass**.

*(Nhóm bổ sung: Chèn ảnh chụp màn hình chạy lệnh `pytest -v`)*

### 5.2. Đánh giá theo tiêu chí đề bài
*(Nhóm bổ sung: Bảng tổng hợp kết quả kiểm tra thực tế các tính năng F1–F5 và bộ 50 tên miền kiểm thử)*

---

## CHƯƠNG 6. KẾT LUẬN, HẠN CHẾ & PHÂN CÔNG ĐÓNG GÓP

### 6.1. Kết luận
Nhóm đã xây dựng hoàn chỉnh hệ thống **BeDuyAI** gồm Server FastAPI + SQLite, Web Dashboard trực quan cho phụ huynh/trẻ em và Windows Agent kèm DNS Proxy, đáp ứng đúng tinh thần minh bạch, không theo dõi lén.

### 6.2. Hạn chế và hướng phát triển
Như đã ghi nhận trong [README.md](file:///c:/Users/ACERR/Desktop/beduyai/README.md#L162-L171), một số hạng mục cần tiếp tục hoàn thiện ở phiên bản triển khai thực tế:
* Bọc kênh truyền **HTTPS (TLS 1.2+)** kèm ghim chứng chỉ (*certificate pinning*).
* Hoàn thiện **WebSocket** đẩy lệnh khẩn (khóa ngay, cộng giờ dưới 5 giây).
* Bổ sung chống CSRF bằng token cho thao tác ghi, giới hạn tần suất đoán mã ghép đôi, mã hóa trường nhạy cảm bằng **AES-GCM**, tác vụ tự xóa dữ liệu sau 90 ngày và gắn `child_id` theo từng bé.

### 6.3. Phân công công việc & Tự đánh giá đóng góp

| Thành viên | Nhiệm vụ chính | Tỉ lệ đóng góp (%) |
|---|---|---|
| **Trình** | Máy chủ FastAPI, mô hình dữ liệu SQLite, API xác thực/chính sách/sự kiện, chữ ký HMAC, kiểm thử `pytest`. | *[Nhóm điền %]* |
| **Duy** | Giao diện Web Dashboard phụ huynh & góc của con, tích hợp REST API (`fetch`), biểu đồ báo cáo, xử lý lỗi HTTP. | *[Nhóm điền %]* |
| **Trí** | Windows Agent, DNS Proxy cục bộ, giám sát ứng dụng & thời lượng, bộ đệm ngoại tuyến, đo hiệu năng M4. | *[Nhóm điền %]* |
