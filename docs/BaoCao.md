# BÁO CÁO ĐỒ ÁN MÔN HỌC MẠNG MÁY TÍNH

**Đề tài:** Xây dựng ứng dụng hỗ trợ quản lý việc sử dụng máy tính của trẻ em — **BeDuyAI**  
*(OpenGuard Kids — "Công cụ đồng hành, không phải phần mềm theo dõi lén")*

* **Trường:** Đại học Khoa học Tự nhiên – ĐHQG TP.HCM (Khoa CNTT)
* **Môn học:** Mạng máy tính
* **Nhóm thực hiện:** Trình – Duy – Trí *(bổ sung họ tên đầy đủ, MSSV, tên giảng viên khi ghép `BaoCao.docx`)*
* **Kho lưu trữ mã nguồn:** `beduyai` (nhánh tích hợp: `tich-hop`)

---

## MỤC LỤC

1. Chương 1: Giới thiệu
2. Chương 2: Yêu cầu và kiến trúc
3. Chương 3: Giao thức và xây dựng hệ thống
4. Chương 4: Bảo mật và quyền riêng tư
5. Chương 5: Kiểm thử, kết quả và hạn chế
6. Chương 6: Phân công, đóng góp và khai báo AI

---

## CHƯƠNG 1. GIỚI THIỆU *(Duy viết — 1,5 trang)*

### 1.1. Bối cảnh
Trẻ em trong độ tuổi **6–11 tuổi** ngày càng sử dụng máy tính thường xuyên để học tập (tra cứu, làm bài, học trực tuyến) và giải trí (vẽ, xem video, chơi trò chơi). Nếu không có giới hạn rõ ràng, trẻ dễ dùng quá thời lượng khuyến nghị hoặc vô tình truy cập những trang web và ứng dụng không phù hợp lứa tuổi. Ngược lại, nếu phụ huynh chỉ áp đặt hoặc giám sát lén, trẻ sẽ mất tin tưởng và tìm cách lách luật.

### 1.2. Mục tiêu
Đồ án xây dựng **BeDuyAI** (OpenGuard Kids) nhằm giúp cha mẹ và con cùng đặt giờ dùng máy tính một cách **minh bạch**, gồm bốn nhóm mục tiêu chính:
1. **Quản lý thời gian:** đặt hạn mức phút/ngày (ngày thường, cuối tuần), lịch tuần 7×48 ô (mỗi ô 30 phút), nhắc trước 10/5/1 phút và ân hạn 60 giây để con kịp lưu bài.
2. **Lọc ứng dụng và website:** chặn/cho phép ứng dụng theo tên tiến trình kèm mã băm SHA-256 và lọc tên miền qua DNS proxy cục bộ kèm SafeSearch.
3. **Báo cáo minh bạch:** hiển thị biểu đồ ngày/tuần, top ứng dụng và tên miền, số lần bị chặn, yêu cầu xin thêm giờ và nhật ký thay đổi mà **cả cha mẹ lẫn con đều xem được**.
4. **Cấu hình và điều khiển từ xa:** phụ huynh chỉnh quy tắc trên Web Dashboard (hỗ trợ điện thoại), đồng bộ xuống máy trẻ qua HTTPS và gửi lệnh khẩn (khóa ngay, cộng giờ, xóa dữ liệu) qua WebSocket.

### 1.3. Nguyên tắc "Công cụ đồng hành, không phải phần mềm theo dõi lén"
* **Luôn hiển thị công khai:** biểu tượng khay hệ thống (Tray UI) luôn xuất hiện trên máy trẻ; sản phẩm **không có chế độ ẩn**.
* **Xem cùng dữ liệu:** trẻ có tài khoản `child` riêng để xem *"Hôm nay em đã dùng gì"* và *"Ai đổi quy tắc?"*.
* **Thu thập tối thiểu:** chỉ lưu 7 trường sự kiện chuẩn (không chụp màn hình, không đọc tin nhắn, không ghi phím bấm, không lưu URL đầy đủ).

### 1.4. Phạm vi sử dụng hợp pháp
BeDuyAI chỉ được thiết kế cho **thiết bị của trẻ em mà phụ huynh có quyền giám hộ hợp pháp**. Việc ghép đôi máy trẻ phải thông qua mã 8 ký tự do chính phụ huynh tạo trên web (điểm ghi nhận sự đồng ý). Không được cài đặt hay sử dụng phần mềm để theo dõi máy tính của người lớn khác.

---

## CHƯƠNG 2. YÊU CẦU VÀ KIẾN TRÚC

### 2.1. Yêu cầu và mức đáp ứng *(Duy viết — 1,5 trang)*

Bảng tóm tắt yêu cầu chính của đề bài và trạng thái hiện tại trên nhánh `tich-hop` (sẽ cập nhật lại lần cuối sau buổi demo 28/12):

| Nhóm | Yêu cầu chính | Mức | Trạng thái |
|---|---|---|---|
| **F1** | Quota ngày thường/cuối tuần, lịch 7×48, nhắc 10/5/1 phút, ân hạn 60 giây | Bắt buộc | Cần thử lại trên máy thật |
| **F1** | Đếm giờ thực sai số ≤ ±30 giây/giờ, chống lùi đồng hồ | Bắt buộc | Xong |
| **F1** | Ngân sách theo nhóm ứng dụng | Nên có | Chưa làm (ghi ở 5.4) |
| **F2** | Chặn ứng dụng theo tên + SHA-256 có thông báo lý do; SafeSearch | Bắt buộc | Cần thử lại trên máy thật |
| **F2** | DNS proxy chặn cả miền con đạt ≥ 95% | Bắt buộc | Xong |
| **F2** | 6 nhóm phân loại, ≥ 200 mục (điều chỉnh tên nhóm & thay miền giả người lớn) | Bắt buộc | Cần sửa trước demo |
| **F3** | Sự kiện đúng 7 trường; biểu đồ ngày/tuần, top 10, màn hình *"Hôm nay em đã dùng gì"* | Bắt buộc | Xong |
| **F3** | Giữ 90 ngày, xóa dữ liệu ở cả hai bên | Bắt buộc | Cần thử lại trên máy thật |
| **F3** | `PRIVACY.md` dạng bảng và bản cho trẻ đọc | Bắt buộc | Đã cập nhật |
| **F3** | Xuất báo cáo CSV | Nên có | Xong |
| **F4** | Mô hình 1 phụ huynh : n trẻ : m thiết bị; quy tắc có version & chữ ký HMAC; nhật ký có IP/cũ/mới | Bắt buộc | Xong |
| **F4** | Áp quy tắc trong 60 giây, lệnh khẩn trong 5 giây | Bắt buộc | Cần đo lại qua Wi-Fi (M4) |
| **F4** | Gỡ cài đặt bằng mật khẩu phụ huynh | Nên có | Chưa làm (ghi ở 5.4) |
| **F5** | Argon2id, khóa 5 lần sai, CSRF, TLS 1.2+, pinning CA, token 15 phút, AES-GCM, phân quyền | Tối thiểu | Xong |
| **F5** | Con dùng tài khoản thường; STRIDE ≥ 8 mối đe dọa; không có chế độ ẩn | Tối thiểu | Cần thử lại / rà soát |

### 2.2. Kiến trúc hệ thống *(Duy viết — 2 trang)*

Hệ thống gồm **ba thành phần chính** hoạt động theo mô hình **Client – Server**:

1. **Máy chủ (`server/main.py` — FastAPI + Uvicorn + SQLite):** Đóng vai trò trung tâm luôn sẵn sàng, lưu toàn bộ dữ liệu (`beduyai.db`), xác thực phụ huynh/trẻ/admin/agent, ký chính sách và lệnh bằng HMAC-SHA256, mã hóa nhật ký kiểm toán bằng AES-GCM, tổng hợp báo cáo và phục vụ giao diện web tĩnh.
2. **Giao diện Web (`dashboard/` — HTML/CSS/JavaScript thuần):** Chạy trên trình duyệt máy tính và điện thoại của cha mẹ (và góc minh bạch của con). Tương tác với máy chủ qua REST API (JSON) kèm cookie phiên `HttpOnly` và mã chống CSRF.
3. **Agent trên Windows (`agent/`):** Gồm Windows Service chạy quyền cao (đếm giờ, chặn ứng dụng, DNS Proxy cục bộ, đồng bộ chính sách, hàng đợi sự kiện ngoại tuyến) và giao diện khay hệ thống `tray_ui.py` hiển thị cho con.

**Vì sao agent chủ động gọi ra máy chủ?**  
Máy tính của trẻ trong gia đình thường nằm sau router NAT, không có địa chỉ IP công cộng cố định, có thể tắt máy hoặc đổi mạng Wi-Fi bất cứ lúc nào. Do đó, việc mở cổng trên máy trẻ để máy chủ gọi vào vừa khó cấu hình vừa mở thêm bề mặt tấn công. Thay vào đó, **agent luôn chủ động kết nối ra máy chủ** qua HTTPS/WSS.

**Giao thức, tầng và cổng của từng kết nối:**

| Kết nối | Giao thức | Tầng | Cổng mặc định | Mục đích |
|---|---|---|---|---|
| Web ↔ Máy chủ | HTTP/HTTPS (JSON, Cookie, CSRF) | Application trên TCP (TLS 1.2+) | `8000` (lab) / `8443` (HTTPS) | Đăng nhập, chỉnh chính sách, xem báo cáo, tạo mã ghép |
| Agent ↔ Máy chủ (đồng bộ) | HTTP/HTTPS + Bearer Token | Application trên TCP (TLS 1.2+) | `8000` / `8443` | Ghép đôi, lấy quy tắc có chữ ký, gửi sự kiện theo lô |
| Agent ↔ Máy chủ (lệnh khẩn) | WebSocket (`ws://` / `wss://`) | Application trên TCP (TLS 1.2+) | `8000` / `8443` | Đẩy lệnh `lock_now`, `add_time`, `wipe_data` dưới 5 giây |
| Trình duyệt trẻ ↔ DNS Proxy | DNS (UDP) | Application trên UDP | `127.0.0.1:53` | Chặn tên miền theo nhóm/danh sách, bật SafeSearch |
| Service ↔ Tray UI | HTTP cục bộ kèm token | Application trên TCP | `127.0.0.1` | Hiển thị đồng hồ, cảnh báo và nút xin thêm giờ |

**Điểm khác với gợi ý ban đầu của đề:**  
Nhóm dùng thư viện chuẩn **`sqlite3`** của Python trực tiếp thay vì ORM SQLAlchemy để mã nguồn gọn nhẹ, dễ kiểm soát các câu lệnh SQL nguyên tử (chống *race condition* khi ghép đôi `UPDATE pairing_codes SET used = 1 ... WHERE used = 0` và chống trùng sự kiện `INSERT OR IGNORE`), đồng thời ít phụ thuộc khi cài đặt trên máy sạch.

*Hình 2.1: Sơ đồ kiến trúc tổng thể hệ thống BeDuyAI (`docs/so-do-kien-truc.png`).*

### 2.3. Mô hình dữ liệu *(Trình viết — 1 trang)*
*[Trình bổ sung nội dung & Hình 2.2]*

---

## CHƯƠNG 3. GIAO THỨC VÀ XÂY DỰNG HỆ THỐNG

### 3.1. Vòng đời và giao thức *(Trình viết — 3 trang)*
*[Trình bổ sung nội dung & Hình 3.1 + Bảng 3.1]*

### 3.2. Máy chủ *(Trình viết — 2 trang)*
*[Trình bổ sung nội dung]*

### 3.3. Agent trên Windows *(Trí viết — 3 trang)*
*[Trí bổ sung nội dung & Hình 3.2, 3.3]*

### 3.4. Giao diện web (`dashboard/`) *(Duy viết — 2 trang)*

Giao diện web được xây dựng bằng HTML5, CSS3 và JavaScript thuần (`dashboard/index.html`, `dashboard/styles.css`, `dashboard/data.js`, `dashboard/app.js`), không cần bước build, hỗ trợ responsive trên điện thoại (tại các mốc `@media` `950px`, `760px`, `480px`).

* **Các trang của cha mẹ:**
  * **Tổng quan (`#dashboard`):** Hiển thị thời lượng đã dùng / hạn mức ngày, thời gian còn lại (đồng hồ mặt trời), yêu cầu đang chờ, biểu đồ nhịp sinh hoạt, thanh điều khiển khẩn (`Khóa ngay`, `Mở khóa`, `+15 phút`) và trạng thái đồng bộ phiên bản quy tắc.
  * **Hồ sơ & thiết bị (`#profiles`):** Tạo mã ghép 8 ký tự qua `POST /pairing-codes` (đếm ngược 10 phút), theo dõi trạng thái `Trực tuyến`/`Ngoại tuyến`, xem phiên bản `applied_version` máy trẻ đã áp, gắn thiết bị với bé (`PUT /devices/{id}/child`), thu hồi thiết bị (`DELETE /devices/{id}`) và quản lý tài khoản con (`/child-accounts`).
  * **Thời gian & lịch tuần (`#schedule`):** Chỉnh hạn mức ngày thường/cuối tuần và lưới lịch 7×48 ô qua `GET/PUT /policy`.
  * **Ứng dụng (`#apps`) & Lọc website (`#web`):** Quản lý `blocked_apps` (kèm SHA-256 tùy chọn), 6 nhóm nội dung (`blocked_categories`), `safesearch` và danh sách tên miền chặn (`blocked_domains`).
  * **Yêu cầu (`#requests`):** Hiển thị `unlock_request` thật từ `GET /events` và nút duyệt cộng giờ gọi `POST /devices/{id}/commands`.
  * **Báo cáo (`#reports`):** Tổng hợp 1 ngày / 7 ngày / 35 ngày từ `GET /reports/summary`, top 10 ứng dụng và tên miền, bảng chi tiết sự kiện và xuất CSV qua `GET /reports/export.csv`.
  * **Nhật ký (`#audit`) & Quyền riêng tư (`#privacy`):** Đọc lịch sử thay đổi từ `GET /audit` (kèm IP, giá trị cũ/mới) và luồng xóa dữ liệu 2 bước (`XAC NHAN`) gọi `DELETE /events` (gửi lệnh `wipe_data`) hoặc `DELETE /me`.
* **Góc của con (`#child`, `#child-report`, `#child-audit`, `#about`):** Trình bày thân thiện để trẻ xem giới hạn, *"Hôm nay em đã dùng gì"* (`GET /child/today`), *"Ai đổi quy tắc?"* (`GET /child/audit`) và giải thích rõ phần mềm làm gì.
* **Cách web gọi máy chủ:** Mọi request đi qua hàm `api()` trong `dashboard/app.js`, tự đính kèm cookie phiên (`credentials: 'same-origin'`) và header `X-CSRF-Token` (đọc từ cookie `csrf_token`) cho các thao tác ghi. Hàm `parseApiError()` hiển thị rõ các mã lỗi `401`, `403`, `409`, `422`, `429` và mất kết nối máy chủ. Mọi chuỗi động đi qua `esc()` để tránh XSS.

*[Chèn sau khi demo: Hình 3.4 tổng quan, Hình 3.5 báo cáo, Hình 3.6 góc của con, Hình 3.7 chụp trên điện thoại thật]*

---

## CHƯƠNG 4. BẢO MẬT VÀ QUYỀN RIÊNG TƯ

### 4.1. Đáp ứng bảng F5 *(Trình viết — 2 trang)*
*[Trình bổ sung nội dung & Hình 4.1]*

### 4.2. Mô hình mối đe dọa *(Trí viết — 1 trang)*
*[Trí bổ sung nội dung]*

### 4.3. Quyền riêng tư và chống lạm dụng *(Duy viết — 1 trang)*

* **Chỉ lưu tối thiểu 7 trường sự kiện:** `ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec`, `policy_id`. Trường `subject` chỉ ghi tên ứng dụng hoặc tên miền, không ghi URL đầy đủ, không chụp màn hình, không đọc tin nhắn hay ghi phím.
* **Thời hạn lưu giữ 90 ngày:** Máy chủ tự động dọn sự kiện cũ quá 90 ngày; ngoài ra phụ huynh có thể chủ động xóa ngay toàn bộ dữ liệu bất cứ lúc nào.
* **Xóa ở cả hai bên:** Khi phụ huynh xác nhận xóa (`DELETE /events`, nhập `XAC NHAN`), máy chủ xóa bảng `events` trên SQLite **và** phát lệnh `wipe_data` qua WebSocket xuống agent (nếu máy con đang tắt, lệnh sẽ chờ và thực thi khi nối lại).
* **Không có chế độ ẩn & minh bạch:** Biểu tượng khay hệ thống luôn hiển thị trên máy trẻ; trẻ có quyền xem báo cáo của mình và nhật ký thay đổi của phụ huynh.
* *(Ghi chú thảo luận nhóm 28/12 về việc tắt biểu tượng khay: giữ cơ chế ngừng ghi hoạt động nhưng vẫn chặn để tránh trẻ lách luật bằng cách tắt biểu tượng — cập nhật lại sau khi chốt).*
* Bảng đặc tả dữ liệu đầy đủ và bản dành cho trẻ đọc nằm tại **`docs/PRIVACY.md`**.

---

## CHƯƠNG 5. KIỂM THỬ, KẾT QUẢ VÀ HẠN CHẾ

### 5.1. Kiểm thử tự động *(Duy viết — 1 trang; Trình đưa kết quả chạy)*
*[Hoàn thiện sau khi chốt ảnh chụp `pytest` — Hình 5.1 và 5.2]*

### 5.2. Nghiệm thu quản lý giờ và lọc nội dung *(Trí viết — 2 trang)*
*[Trí bổ sung nội dung]*

### 5.3. Nghiệm thu báo cáo và điều khiển từ xa *(Duy viết — 1 trang)*
*[Hoàn thiện bảng tiêu chí / cách thử / kết quả đo / đạt hay chưa sau buổi demo 28/12]*

### 5.4. Hạn chế và hướng phát triển *(Trí viết — 1 trang; Trình và Duy góp ý)*
*[Trí, Trình, Duy chốt sau buổi demo 28/12]*

---

## CHƯƠNG 6. PHÂN CÔNG, ĐÓNG GÓP VÀ KHAI BÁO AI *(Duy gom — 1 trang)*

### 6.1. Bảng phân công và tỉ lệ đóng góp

| Thành viên | Nhiệm vụ chính | Tỉ lệ đóng góp (%) |
|---|---|---|
| **Trình** | Máy chủ `server/main.py`, mô hình dữ liệu SQLite, API/WebSocket, bảo mật F5, dựng bản đầu giao diện web, tổng hợp báo cáo `BaoCao.docx`, phụ lục M1. | *[Chốt trong buổi họp 28/12]* |
| **Duy** | Phát triển tiếp giao diện web `dashboard/`, nối API, báo cáo hiển thị, góc của con, `PRIVACY.md`, `AI_USAGE.md`, quay/dựng video demo, phụ trách viết chương 1, 2.1, 2.2, 3.4, 4.3, 5.1, 5.3, chương 6. | *[Chốt trong buổi họp 28/12]* |
| **Trí** | Agent Windows (`agent/`), DNS proxy, quản lý quota/ứng dụng, đo lường M2–M6, `THREATMODEL.md` (STRIDE). | *[Chốt trong buổi họp 28/12]* |

### 6.2. Khai báo sử dụng AI
Xem chi tiết từng thành viên, công cụ, mục đích và cách kiểm chứng tại **`docs/AI_USAGE.md`** và **`agent/AI_USAGE.md`**.

### 6.3. Tài liệu tham khảo
*[Bổ sung khi ghép file `BaoCao.docx` cuối]*
