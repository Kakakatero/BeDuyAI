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
Agent là phần chạy trên máy của con, viết bằng Python, nằm trong thư mục `agent/`. Nó đếm thời gian dùng máy, đóng ứng dụng bị chặn và lọc tên miền. Cha mẹ đặt quy tắc trên web. Agent hỏi máy chủ mỗi 60 giây, thấy bản mới thì kiểm tra chữ ký, áp dụng rồi lưu vào SQLite. Khi mất mạng, agent dùng tiếp bản đã lưu.

#### 3.3.1. Service và biểu tượng khay

Agent gồm hai chương trình. `agent_service.py` là một Windows Service, tức chương trình Windows tự chạy nền khi bật máy. Nó chạy bằng SYSTEM, tài khoản có quyền cao nhất trên máy, nên theo phân quyền mặc định của Windows thì tài khoản thường của con không tắt được. `tray_ui.py` là biểu tượng ông mặt trời ở khay hệ thống, chạy trong phiên đăng nhập của con với quyền của con.

Nhóm tách làm hai vì Windows đặt mọi service ở phiên 0, một phiên không có màn hình cho người dùng. Trong bản hiện tại, service lấy thời gian không chạm chuột, bàn phím từ Tray UI trong phiên của con. Con tắt được Tray UI, nên service giữ việc chặn và đếm giờ, còn Tray UI lo phần hiển thị và khóa màn hình. Phần cài service SYSTEM và chạy bằng tài khoản trẻ riêng còn chờ thử thực tế (mục 5.4).

Hai chương trình nói chuyện với nhau bằng HTTP tại `127.0.0.1:47800`. Đây là địa chỉ loopback: gói tin quay lại ngay trong máy, không ra card mạng, nên máy khác trong LAN không gọi vào được. Cứ 2 giây, Tray UI gửi `GET /status` kèm số giây con không chạm máy và nhận về trạng thái, thời gian còn lại, thông báo mới. Khi con bấm "Xin thêm giờ", nó gửi `POST /unlock-request`.

Mỗi request phải kèm token, một chuỗi ngẫu nhiên 128 bit mà service tạo lại mỗi lần khởi động và ghi vào file `local_token`. JavaScript của một trang web lạ có thể gửi request tới `127.0.0.1` nhưng không đọc được file trên ổ đĩa, nên không có token và bị trả mã 403. Con thì đọc được file này, vì Tray UI chạy bằng tài khoản của con. Mục 4.2 nói về rủi ro đó.

Nếu Tray UI im lặng quá 15 giây, service coi như nó đã bị tắt và làm ba việc:

- Ngừng ghi trang web và ứng dụng con dùng, vì đề không cho phép theo dõi ẩn.
- Vẫn chặn và vẫn đếm giờ, để tắt biểu tượng không thành cách thoát quy tắc.
- Yêu cầu mở lại Tray UI. Nếu máy đang ở trạng thái khóa thì gọi lệnh khóa Windows. Nhóm mới kiểm tra nhánh xử lý này bằng test, chưa xác nhận hoạt động dưới service SYSTEM.

Hình 3.2 là popup con thấy khi bấm vào biểu tượng: số phút còn lại, thời gian đã dùng, trang hoặc ứng dụng vừa bị chặn kèm lý do, và tình trạng kết nối máy chủ.

*[Chèn Hình 3.2: Popup của con, chụp khi agent đang chạy]*

#### 3.3.2. Đếm giờ (`quota_manager.py`)

Đồng hồ ở góc màn hình có thể bị chỉnh, nên agent đo thời gian bằng đồng hồ đơn điệu (monotonic clock). Loại đồng hồ này giống đồng hồ bấm giờ: chỉ tăng, và không đổi khi ai đó sửa giờ Windows. Mỗi giây agent cộng khoảng thời gian vừa trôi qua vào bộ đếm, tối đa 5 giây một lần, nhờ vậy lúc máy ngủ không bị tính.

Hôm nay là ngày nào, thứ mấy và đang ở ô nào của lịch 7×48 thì agent lấy theo giờ máy chủ. Mỗi nhịp tim 60 giây, agent đọc header `Date` trong phản hồi HTTP làm mốc rồi tính tiếp bằng đồng hồ đơn điệu. Giờ Windows lệch quá 5 phút thì agent ghi cảnh báo và báo cho con. Bộ đếm về 0 khi sang ngày mới theo giờ máy chủ, nên chỉnh đồng hồ Windows tới hay lùi đều không được thêm giờ. Riêng lúc máy khởi động mà chưa có mạng, agent phải tạm dùng giờ Windows.

Con không chạm chuột hay bàn phím từ 5 phút trở lên thì agent ngừng cộng giờ. Năm phút đầu vẫn bị tính, vì phải hết khoảng đó agent mới kết luận con đã rời máy. Bộ đếm được lưu xuống SQLite mỗi 30 giây và khi agent dừng bình thường. Nếu tiến trình bị tắt đột ngột, phần thời gian sau lần lưu gần nhất có thể mất; phép thử M5 chưa đo riêng phần này.

| Tình huống | Agent làm gì |
|---|---|
| Còn 10, 5, 1 phút | Hiện thông báo nhắc giờ |
| Hết giờ trong ngày | Cho 60 giây ân hạn để con lưu bài, rồi khóa |
| Ngoài khung giờ của lịch | Khóa ngay, không ân hạn |
| Cha mẹ bấm khóa từ xa | Khóa ngay, tới khi được cộng giờ hoặc sang ngày mới |

Khi máy ở trạng thái khóa, Tray UI gọi hàm `LockWorkStation` của Windows để đưa máy về màn hình khóa. Con đăng nhập lại thì khoảng 2 giây sau máy khóa tiếp.

#### 3.3.3. Chặn ứng dụng (`app_monitor.py`)

Mỗi 2 giây agent quét các chương trình đang chạy trong phiên của con. Một luật chặn gồm tên file và có thể kèm mã SHA-256, chuỗi 64 ký tự hex tính từ toàn bộ nội dung file. Chỉ cần khớp tên hoặc khớp mã là agent đóng ứng dụng. Con đổi tên `game.exe` thành `hoc_bai.exe` thì nội dung file không đổi, nên mã vẫn khớp. Ngược lại, khi trò chơi cập nhật bản mới, mã thay đổi nhưng tên thường giữ nguyên.

Tính SHA-256 phải đọc hết file, nên agent nhớ kết quả và chỉ tính lại khi kích thước hoặc thời điểm sửa file thay đổi. Agent bỏ qua mọi file trong `C:\Windows` để khỏi đóng nhầm chương trình hệ thống.

Sau khi đóng ứng dụng, agent hiện thông báo kèm lý do (hình 3.3). Nếu nhận ra bằng SHA-256, thông báo ghi rõ là file đã bị đổi tên.

*[Chèn Hình 3.3: Thông báo chặn ứng dụng]*

#### 3.3.4. DNS proxy (`dns_proxy.py`)

Muốn mở một trang, trình duyệt phải hỏi DNS để đổi tên miền thành địa chỉ IP. Khi cài agent, DNS của card mạng được đặt thành `127.0.0.1`, nên câu hỏi đi từ trình duyệt qua Windows tới proxy của agent ở cổng UDP 53. Proxy đọc tên miền trong gói tin rồi xử lý theo một trong ba cách:

1. Miền bị chặn: trả lời NXDOMAIN, mã lỗi DNS nghĩa là "tên miền không tồn tại". Trình duyệt không có địa chỉ IP nên không mở được trang.
2. Trang tìm kiếm của Google, YouTube, Bing: chuyển sang bản SafeSearch.
3. Các miền còn lại: hỏi tiếp DNS thật ở `8.8.8.8` rồi gửi câu trả lời về.

Để chặn cả miền con, proxy bỏ dần từng phần bên trái của tên. Với `a.b.facebook.com`, nó tra lần lượt `a.b.facebook.com`, `b.facebook.com` rồi `facebook.com`. Một luật `facebook.com` vì thế chặn mọi miền con mà không đụng tới `notfacebook.com`.

Danh sách chặn có 232 mục chia thành 6 nhóm: mạng xã hội, trò chơi, người lớn, cờ bạc, mua sắm, phim và video. Cha mẹ bật tắt từng nhóm trên web và thêm được miền riêng. Nhóm người lớn trong bản nộp chỉ có miền mô phỏng dạng `nguoi-lon01.example`, vì đề cấm nộp kèm tên miền thật; cách nạp danh sách thật ghi trong `agent/README.md`. Ngoài 6 nhóm này, agent luôn chặn 46 miền của các dịch vụ giúp đi vòng qua proxy: máy chủ DNS-over-HTTPS, web proxy và VPN.

*[Trí cập nhật khi nhóm chốt bảng quy đổi sang 6 nhóm của đề]*

SafeSearch dùng bản ghi CNAME, loại bản ghi nói rằng "tên này là bí danh của tên kia". Khi máy hỏi `www.google.com`, proxy trả lời đó là bí danh của `forcesafesearch.google.com`, và Google tự lọc kết quả ở phía họ. YouTube và Bing cũng có địa chỉ riêng như vậy là `restrict.youtube.com` và `strict.bing.com`.

Mỗi câu trả lời DNS có TTL, số giây máy được phép nhớ nó. Nếu DNS thật cho nhớ 5 phút, một trang vừa bị chặn vẫn vào được cho tới khi hết 5 phút đó. Proxy vì vậy hạ TTL xuống tối đa 30 giây, và agent xóa bộ nhớ DNS của Windows mỗi khi nhận quy tắc mới.

Câu hỏi DNS chỉ có tên miền. Đường dẫn và nội dung trang nằm trong HTTPS đã mã hóa, nên agent không đọc được con xem gì, và cũng không chặn riêng được một video. Kết quả đo nằm ở mục 5.2.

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
Nhóm phân tích theo STRIDE, cách chia mối đe dọa thành sáu loại. Bảng dưới lấy mỗi loại một ví dụ; bản đầy đủ gồm 10 mối đe dọa nằm ở `docs/THREATMODEL.md`.

| Loại | Mối đe dọa | Cách chống |
|---|---|---|
| Giả mạo (S) | Máy lạ trong LAN giả làm máy chủ | HTTPS với TLS 1.2 trở lên, agent chỉ tin CA của nhóm |
| Sửa đổi (T) | Sửa quy tắc trên đường truyền, ví dụ tăng số phút | Máy chủ ký HMAC-SHA256, agent từ chối khi chữ ký sai |
| Chối bỏ (R) | Cha mẹ nói mình không đổi quy tắc | Nhật ký ghi thời điểm, IP, giá trị cũ và mới |
| Lộ thông tin (I) | Đổi `device_id` để xem dữ liệu nhà khác | Mọi truy vấn đều kiểm tra chủ của thiết bị |
| Từ chối dịch vụ (D) | Dò mã ghép đôi liên tục | Mã dùng một lần, hạn 10 phút; một IP sai 20 lần thì bị chặn 15 phút |
| Leo thang quyền (E) | Con sửa file của agent để chạy mã bằng quyền SYSTEM | Cài vào `C:\Program Files`, nơi tài khoản thường chỉ được đọc |

#### Kịch bản 1: chính con là người tấn công

Con dùng máy hằng ngày nên có nhiều cơ hội vượt chặn nhất. Biện pháp nền là cho con dùng tài khoản Windows thường, loại tài khoản không đổi được giờ máy và DNS của card mạng. Nhóm đã thử một số cách vượt (phụ lục M3, M6):

- Lùi đồng hồ 3 giờ: bộ đếm vẫn tăng, từ 20 lên 72 giây. Chỉnh sang ngày mai: bộ đếm không về 0, từ 85 lên 99 giây.
- Đổi tên ứng dụng bị chặn: agent nhận ra bằng SHA-256 và đóng.
- Sửa file `hosts`: vượt được trên máy thử, vì máy này cho mọi tài khoản ghi file đó. Phải trả quyền về mặc định trước khi dùng.
- Hỏi tên miền qua DNS-over-HTTPS: vượt được ngày 05/12. Nhóm đã thêm danh sách chặn các máy chủ này nhưng chưa thử lại trên trình duyệt.

Nhóm biết một lỗ hổng chưa vá, nằm ở `local_token` (xem thêm mục 5.4). Con đọc được file này, nên một chương trình khác có thể tắt Tray UI rồi dùng token báo với service rằng không ai chạm máy. Nhóm thử mô phỏng ngày 28/12 (`docs/measurements/m3/20261228-tray-gia`): agent ngừng đếm giờ, và khi máy đang ở trạng thái khóa cũng không mở lại Tray UI hay khóa Windows. Trẻ 6 đến 11 tuổi khó tự viết chương trình như vậy, nhưng có thể nhận từ người khác.

#### Kịch bản 2: sản phẩm bị dùng để theo dõi người lớn

Ai đó có thể cài agent lên máy của vợ, chồng hoặc nhân viên. Nhóm không làm chế độ ẩn. Biểu tượng luôn nằm ở khay hệ thống, và khi nó biến mất quá 15 giây thì agent ngừng ghi trang web, ứng dụng đã dùng, chỉ còn ghi các lần bị chặn. Người bị quản lý xem được dữ liệu về mình và biết ai đã đổi quy tắc. Agent không chụp màn hình, không ghi phím, không lưu đường dẫn trang.

Phần mềm không biết người ngồi trước máy là trẻ em hay người lớn. Người có quyền quản trị và biết lập trình cũng có thể sửa mã nguồn để bỏ biểu tượng. Phần này nhóm chỉ giới hạn được bằng phạm vi sử dụng hợp pháp ở mục 1.4.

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

Nhóm dùng agent thật trên Windows 11, Python 3.14.0 để đo F1 và F2. Script hỏi trạng thái qua HTTP loopback hoặc gửi truy vấn DNS tới cổng thử của proxy. Các kết quả dưới đây lấy từ CSV/TXT trong `docs/measurements/`; chưa thay cho nghiệm thu Windows Service bằng tài khoản trẻ riêng.

#### 5.2.1. Quản lý thời gian (F1)

Lần đo ngày 04/12 chạy agent liên tục khoảng một giờ, chưa ghép đôi máy chủ, đặt hạn mức đủ lớn để không khóa giữa chừng. Script báo `idle=0` qua API nội bộ, rồi so `used_sec` với `time.perf_counter()`. Agent đếm 3602 giây trong 3602,1 giây đo, lệch -0,1 giây/giờ, nằm trong yêu cầu ±30 giây/giờ. Vì `used_sec` là số nguyên, từng lần đọc có thể lệch do làm tròn. Nguồn: [kết quả F1](measurements/f1_quota_20261204-152945.txt) và [CSV](measurements/f1_quota_20261204-152945.csv).

| Tiêu chí | Cách kiểm tra và kết quả | Mức kết luận |
|---|---|---|
| Sai số đếm giờ ≤ ±30 giây/giờ | Đo liên tục như trên, sai số -0,1 giây/giờ | Đạt trong điều kiện đo |
| Hạn mức ngày thường/cuối tuần, lịch 7×48 | `test_rules.py` kiểm tra chọn hạn mức và khóa khi ngoài lịch | Qua test tự động; cần thử trên tài khoản trẻ |
| Nhắc 10/5/1 phút, ân hạn 60 giây | Test kiểm tra sự kiện nhắc và chuyển từ `grace` sang `locked` | Qua test logic; chưa nghiệm thu thông báo và khóa màn hình thật |
| Không tính khi rảnh tay hoặc máy ngủ | Test kiểm tra tín hiệu idle và bước đồng hồ bị gián đoạn | Qua test logic; cần thử bằng thao tác thật của trẻ |
| Chống đổi giờ Windows sau khi nối máy chủ | Đo M6 ngày 28/12: lùi 3 giờ, bộ đếm 20 → 72 giây; lùi về hôm qua, 72 → 84 giây; tiến sang ngày mai, 85 → 99 giây. Hạn mức giữ 60 phút | Đạt trong phép thử có máy chủ giả gửi giờ thật |
| Giữ bộ đếm khi khởi động lại | `test_restart_keeps_used_time` kiểm tra đọc lại giá trị đã lưu | Qua test; chưa đo phần thời gian mất khi tiến trình bị tắt đột ngột |

Một lượt F1 khác cùng ngày đếm 3209 giây trong khoảng 3602 giây, file tổng hợp ghi không đạt. Ghi chú kèm số đo xác nhận máy ngủ giữa chừng, trong khi đồng hồ chuẩn của script vẫn chạy. Nhóm giữ lại [lượt bị gián đoạn](measurements/f1_quota_20261204-203644.txt) và loại khỏi kết luận sai số khi máy hoạt động liên tục.

Số đo đổi giờ có tại [M6 ngày 28/12](measurements/m6_clock_20261228-105544.txt). Bước tiến sang ngày mai chỉ kéo dài khoảng 3 giây trước khi Windows tự chỉnh lại, theo ghi chú trong [M6 chi tiết](measurements/M6_dong_ho.md). Kết quả này chưa xác nhận trường hợp khởi động agent khi mất mạng và chưa có mốc giờ máy chủ.

#### 5.2.2. Lọc website và ứng dụng (F2)

Nhóm đo lại DNS ngày 28/12 sau khi thay danh sách người lớn bằng miền mô phỏng. Tập thử có 50 miền cần chặn, gồm cả miền con, và 20 miền giáo dục đối chứng. Script gửi truy vấn DNS qua UDP tới proxy, đối chiếu mã trả lời với hành động `block` của agent để tránh tính miền vốn không tồn tại là chặn thành công.

| Tiêu chí | Kết quả hoặc bằng chứng | Mức kết luận |
|---|---|---|
| Chặn ≥ 95% tập thử | Chặn 48/50 miền, đạt 96%; còn lọt `agar.io`, `slither.io` | Đạt trên tập tự soạn |
| Tách miền mô phỏng khỏi miền thật | Có 7 miền `.example`; chỉ tính miền thật là 41/43, đạt 95,3% | Chưa kiểm chứng trang người lớn thật |
| Không chặn nhầm miền giáo dục | Chặn nhầm 0/20 | Đạt trên tập đối chứng |
| Chặn cả miền con | Tập đo có `www.facebook.com`, `m.facebook.com`; test kiểm tra tra cứu hậu tố | Có bằng chứng ở mức DNS |
| Danh sách đủ 6 nhóm, ≥ 200 mục | File đo ghi 232 mục trong 6 nhóm; nhóm người lớn là miền mô phỏng | Đủ số mục; còn chờ chốt ánh xạ nhóm theo đề |
| Nhận ứng dụng đổi tên bằng SHA-256 | M3 dùng PING.EXE chép thành `hoc_bai_m3.exe`; AppMonitor đóng tiến trình thật, khớp SHA-256. Lần quét đầu mất 6,37 giây | Đạt ở phép thử thành phần; chưa kết luận chu kỳ đóng app của service |
| SafeSearch và thông báo lý do | Có mã xử lý cho Google, YouTube, Bing; tập miền giáo dục lần đo này không đi qua SafeSearch | Chưa nghiệm thu tìm kiếm và thông báo trên trình duyệt, Tray UI thật |

Nguồn: [F2 tổng hợp](measurements/f2_block_20261228-101355.txt), [F2 CSV](measurements/f2_block_20261228-101355.csv) và [M3 ứng dụng đổi tên](measurements/m3/20261205-164659/results.json). Tập F2 do Trí và AI soạn, chưa có tập thử chính thức của đề để đối chiếu. Nhóm chưa dùng các kết quả này để kết luận mọi đường truy cập web đều bị chặn; DoH, proxy và các đường vòng đã ghi ở M3 và mục 5.4.

### 5.3. Nghiệm thu báo cáo và điều khiển từ xa *(Duy viết — 1 trang)*
*[Hoàn thiện bảng tiêu chí / cách thử / kết quả đo / đạt hay chưa sau buổi demo 28/12]*

### 5.4. Hạn chế và hướng phát triển *(Trí viết — 1 trang; Trình và Duy góp ý)*

Các hạn chế dưới đây được ghi nhận từ số đo, phép thử thành phần và phần mã nguồn hiện có. Hướng sửa chưa được tính là chức năng hoàn thành.

- Con có thể giả làm Tray UI để ngừng đếm giờ và tránh nhánh khóa máy. Phép mô phỏng ngày 28/12 cho thấy khi Tray giả báo rảnh tay thì bộ đếm không tăng; ở trạng thái `locked`, agent không gọi khóa hay mở lại Tray. Phần chặn DNS và ứng dụng nằm riêng trong service. Hướng sửa là service tự xác định việc dùng máy và thực hiện khóa trong phiên người dùng, giảm phụ thuộc vào thông tin do Tray UI gửi. Chưa vá.
- DNS proxy chỉ xử lý DNS qua UDP. Phép thử M3 đã đi vòng bằng API DoH và proxy CONNECT; truy cập bằng IP mới xác nhận tới máy chủ, chưa chứng minh mở được trang HTTPS. Chưa thử DoT hoặc VPN thật. Hướng bổ sung là kiểm tra chính sách tắt DoH của trình duyệt và nghiên cứu lọc kết nối bằng WFP. Chưa triển khai WFP.
- Danh sách 6 nhóm có đủ số mục nhưng còn chờ cả nhóm chốt ánh xạ theo đề. Nhóm người lớn chỉ dùng miền mô phỏng; F2 chưa kiểm chứng nội dung người lớn thật. Cần dùng tập thử được thống nhất và đo lại sau khi cập nhật danh sách.
- Chống đổi giờ còn phụ thuộc mốc giờ máy chủ. Khi agent vừa khởi động mà chưa nối được máy chủ, nó dùng giờ Windows; `ts` của sự kiện cũng còn theo giờ máy. Bộ đếm lưu định kỳ nên có thể mất phần chưa lưu khi bị tắt đột ngột. Cần thử thêm các trường hợp này trước khi kết luận chống khởi động lại để lấy thêm giờ.
- Việc giữ luật khi mất máy chủ mới được thử bằng cách tắt tiến trình máy chủ trên cùng máy. M4 chỉ đo tới lúc agent đổi trạng thái, M5 khởi động lại agent bằng script. Chưa đo qua Wi-Fi, HTTPS/WSS với máy Trình, chưa đo thời điểm khóa màn hình thật và chưa thử SCM tự phục hồi service.
- M3 phát hiện tài khoản không nâng quyền ghi được file `hosts` và file agent trong thư mục thử trên ổ D:. Bản cài trong Program Files, ACL của thư mục dữ liệu và khả năng bảo vệ service cần thử bằng tài khoản trẻ riêng. Khóa HMAC dùng chung còn nằm trên máy trẻ; hướng sau là chữ ký khóa công khai để agent chỉ giữ khóa kiểm tra.
- Báo cáo hoạt động còn tính cả ứng dụng chạy nền và truy vấn DNS nền. Sự kiện chưa gửi được giữ lại kể cả khi quá thời hạn lưu thông thường. Khi xóa dữ liệu lúc agent ngoại tuyến, còn nguy cơ heartbeat gửi sự kiện cũ trước khi nhận `wipe_data`; cần cùng Trình thử và chốt cách xử lý. Ngân sách theo nhóm ứng dụng và gỡ cài đặt bằng mật khẩu phụ huynh chưa làm.

Trước khi nộp, nhóm cần chụp Hình 3.2, 3.3; thử F1, F2, F5 và M3 mục 5/6/7 bằng môi trường phù hợp; đo M4/M5 qua Wi-Fi và chốt cách xử lý khi mất biểu tượng khay. Checklist cùng vị trí ghi bằng chứng nằm trong [bàn giao phần Trí](TRI-BAN-GIAO.md). Những mục còn trống được giữ trạng thái chưa thử.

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
