# Báo cáo đồ án Mạng máy tính: BeDuyAI

Xây dựng ứng dụng theo dõi thời gian sử dụng thiết bị ở trẻ em. Lớp 25C01, Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM.

- Giảng viên: ThS. Đỗ Hoàng Cường, ThS. Huỳnh Thụy Bảo Trân
- Nhóm: Lê Khánh Trình, Nguyễn Phạm Phước Duy, Trần Đặng Minh Trí

Bản nộp là `BaoCao.docx`, nội dung giống tệp này.

## CHƯƠNG 1. GIỚI THIỆU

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



## CHƯƠNG 2. YÊU CẦU VÀ KIẾN TRÚC

### 2.1. Yêu cầu và mức đáp ứng

Bảng 2.1 tóm tắt yêu cầu chính của đề bài và trạng thái hiện tại.

*Bảng 2.1. Yêu cầu chính và trạng thái*

| Nhóm | Yêu cầu chính | Mức | Trạng thái |
|---|---|---|---|
| **F1** | Quota ngày thường/cuối tuần, lịch 7×48, nhắc 10/5/1 phút, ân hạn 60 giây | Bắt buộc | Qua kiểm thử; chưa nghiệm thu bằng tài khoản trẻ |
| **F1** | Đếm giờ thực sai số ≤ ±30 giây/giờ, chống lùi đồng hồ | Bắt buộc | Xong |
| **F1** | Ngân sách theo nhóm ứng dụng | Nên có | Chưa làm (ghi ở 5.4) |
| **F2** | Chặn ứng dụng theo tên + SHA-256 có thông báo lý do; SafeSearch | Bắt buộc | Chặn ứng dụng xong; SafeSearch chưa thử trên trình duyệt |
| **F2** | DNS proxy chặn cả miền con đạt ≥ 95% | Bắt buộc | Xong |
| **F2** | 6 nhóm phân loại, ≥ 200 mục (nhóm người lớn dùng miền mô phỏng) | Bắt buộc | Đủ 232 mục; cách chia nhóm khác đề (mục 3.3.4) |
| **F3** | Sự kiện đúng 7 trường; biểu đồ ngày/tuần, top 10, màn hình *"Hôm nay em đã dùng gì"* | Bắt buộc | Xong |
| **F3** | Giữ 90 ngày, xóa dữ liệu ở cả hai bên | Bắt buộc | Qua kiểm thử; chưa thử trên hai máy |
| **F3** | `PRIVACY.md` dạng bảng và bản cho trẻ đọc | Bắt buộc | Đã cập nhật |
| **F3** | Xuất báo cáo CSV | Nên có | Xong |
| **F4** | Mô hình 1 phụ huynh : n trẻ : m thiết bị; quy tắc có version & chữ ký HMAC; nhật ký có IP/cũ/mới | Bắt buộc | Xong |
| **F4** | Áp quy tắc trong 60 giây, lệnh khẩn trong 5 giây | Bắt buộc | Lệnh khẩn đạt qua Wi-Fi; quy tắc mới đo trên một máy |
| **F4** | Gỡ cài đặt bằng mật khẩu phụ huynh | Nên có | Chưa làm (ghi ở 5.4) |
| **F5** | Argon2id, khóa 5 lần sai, CSRF, TLS 1.2+, pinning CA, token 15 phút, AES-GCM, phân quyền | Tối thiểu | Xong |
| **F5** | Con dùng tài khoản thường; STRIDE ≥ 8 mối đe dọa; không có chế độ ẩn | Tối thiểu | STRIDE và không ẩn: xong; chưa thử tài khoản trẻ riêng |

### 2.2. Kiến trúc hệ thống

Hệ thống gồm **ba thành phần chính** hoạt động theo mô hình **Client – Server** (Hình 2.1):

![Hình 2.1. Kiến trúc tổng thể của BeDuyAI](hinh/h2_1_kien_truc.png)

*Hình 2.1. Kiến trúc tổng thể của BeDuyAI*

1. **Máy chủ (`server/main.py` — FastAPI + Uvicorn + SQLite):** Đóng vai trò trung tâm luôn sẵn sàng, lưu toàn bộ dữ liệu (`beduyai.db`), xác thực phụ huynh/trẻ/admin/agent, ký chính sách và lệnh bằng HMAC-SHA256, mã hóa nhật ký kiểm toán bằng AES-GCM, tổng hợp báo cáo và phục vụ giao diện web tĩnh.
2. **Giao diện Web (`dashboard/` — HTML/CSS/JavaScript thuần):** Chạy trên trình duyệt máy tính và điện thoại của cha mẹ (và góc minh bạch của con). Tương tác với máy chủ qua REST API (JSON) kèm cookie phiên `HttpOnly` và mã chống CSRF.
3. **Agent trên Windows (`agent/`):** Gồm Windows Service chạy quyền cao (đếm giờ, chặn ứng dụng, DNS Proxy cục bộ, đồng bộ chính sách, hàng đợi sự kiện ngoại tuyến) và giao diện khay hệ thống `tray_ui.py` hiển thị cho con.

**Vì sao agent chủ động gọi ra máy chủ?**
Máy tính của trẻ trong gia đình thường nằm sau router NAT, không có địa chỉ IP công cộng cố định, có thể tắt máy hoặc đổi mạng Wi-Fi bất cứ lúc nào. Do đó, việc mở cổng trên máy trẻ để máy chủ gọi vào vừa khó cấu hình vừa mở thêm bề mặt tấn công. Thay vào đó, **agent luôn chủ động kết nối ra máy chủ** qua HTTPS/WSS.

Bảng 2.2 liệt kê giao thức, tầng và cổng của từng kết nối.

*Bảng 2.2. Giao thức, tầng và cổng*

| Kết nối | Giao thức | Tầng | Cổng mặc định | Mục đích |
|---|---|---|---|---|
| Web ↔ Máy chủ | HTTP/HTTPS (JSON, Cookie, CSRF) | Ứng dụng, trên TCP (TLS 1.2+) | `8000` (lab) / `8443` (HTTPS) | Đăng nhập, chỉnh chính sách, xem báo cáo, tạo mã ghép |
| Agent ↔ Máy chủ (đồng bộ) | HTTP/HTTPS + Bearer Token | Ứng dụng, trên TCP (TLS 1.2+) | `8000` / `8443` | Ghép đôi, lấy quy tắc có chữ ký, gửi sự kiện theo lô |
| Agent ↔ Máy chủ (lệnh khẩn) | WebSocket (`ws://` / `wss://`) | Ứng dụng, trên TCP (TLS 1.2+) | `8000` / `8443` | Đẩy lệnh `lock_now`, `add_time`, `wipe_data` dưới 5 giây |
| Trình duyệt trẻ ↔ DNS Proxy | DNS (UDP) | Ứng dụng, trên UDP | `127.0.0.1:53` | Chặn tên miền theo nhóm/danh sách, bật SafeSearch |
| Service ↔ Tray UI | HTTP cục bộ kèm token | Ứng dụng, trên TCP | `127.0.0.1:47800` | Hiển thị đồng hồ, cảnh báo và nút xin thêm giờ |

**Điểm khác với gợi ý ban đầu của đề:**
Nhóm dùng thư viện chuẩn **`sqlite3`** của Python trực tiếp thay vì ORM SQLAlchemy để mã nguồn gọn nhẹ, dễ kiểm soát các câu lệnh SQL nguyên tử (chống *race condition* khi ghép đôi `UPDATE pairing_codes SET used = 1 ... WHERE used = 0` và chống trùng sự kiện `INSERT OR IGNORE`), đồng thời ít phụ thuộc khi cài đặt trên máy sạch.



### 2.3. Mô hình dữ liệu
Máy chủ lưu dữ liệu trong một tệp SQLite gồm 12 bảng, bật chế độ WAL để đọc và ghi cùng lúc không chặn nhau (Hình 2.2, lược bớt hai bảng đếm lần đăng nhập sai). Vì viết SQL trực tiếp như đã nêu ở mục 2.2, khi thêm cột mới nhóm phải tự viết lệnh `ALTER TABLE`; các lệnh này chạy lúc máy chủ khởi động và bỏ qua nếu cột đã có.

*Bảng 2.3. Các bảng dữ liệu*

| Bảng | Lưu gì |
|---|---|
| `users` | Email, mật khẩu đã băm, vai trò (cha mẹ, con, quản trị), và tài khoản con thuộc cha mẹ nào |
| `sessions` | Phiên đăng nhập, hạn 12 giờ, kèm mã CSRF |
| `devices` | Máy thuộc cha mẹ nào, gắn với bé nào, lần cuối trực tuyến, đang áp phiên bản quy tắc mấy |
| `policies` | Quy tắc: số phút mỗi ngày, lịch 7×48, tên miền, ứng dụng, nhóm nội dung, SafeSearch, số phiên bản |
| `pairing_codes` | Mã ghép đôi đã băm, hạn 10 phút, đã dùng hay chưa |
| `device_tokens` | Token của máy đã băm, loại, hạn, đã thu hồi hay chưa |
| `commands` | Lệnh khẩn và trạng thái của từng lệnh |
| `events` | Sự kiện, đúng 7 trường theo đề, cộng một mã băm để chống trùng |
| `usage_daily` | Số giây đã dùng của mỗi máy trong mỗi ngày |
| `audit_log` | Nhật ký thay đổi, có địa chỉ IP, giá trị cũ và mới |
| `login_failures`, `login_attempts` | Số lần đăng nhập sai theo email và theo IP |

![Hình 2.2. Mô hình dữ liệu của máy chủ](hinh/h2_2_mo_hinh_du_lieu.png)

*Hình 2.2. Mô hình dữ liệu của máy chủ*

#### 2.3.1. Quan hệ 1 cha mẹ, n con, m máy

Tài khoản con là một dòng trong `users`, trỏ về cha mẹ qua `parent_id`. Mỗi máy có `owner_id` là cha mẹ và `child_id` là bé dùng máy đó. Máy chưa gắn với bé nào được coi là máy dùng chung và mọi bé trong nhà đều thấy. Bé chỉ xem được máy của mình và máy dùng chung, không xem được máy của anh chị em.

Cột `child_id` của sự kiện do máy chủ tự ghi theo máy đã gắn. Giá trị do máy của trẻ gửi lên không được tin, vì trẻ có thể sửa.

Quy tắc hiện đặt theo tài khoản cha mẹ, nên mọi máy trong nhà dùng chung một bộ quy tắc. Tách quy tắc theo từng bé là việc nhóm chưa làm (mục 5.4).

#### 2.3.2. Số phút đã dùng lấy từ đâu

Ban đầu nhóm cộng thời lượng của các sự kiện đóng ứng dụng. Cách này sai, vì hai ứng dụng mở cùng lúc bị cộng hai lần. Nhóm đổi sang lấy số giây từ bộ đếm quota của agent, gửi kèm mỗi nhịp tim. Trong một ngày bộ đếm chỉ tăng, nên máy chủ chỉ nhận số lớn hơn số đang lưu.




## CHƯƠNG 3. GIAO THỨC VÀ XÂY DỰNG HỆ THỐNG

### 3.1. Vòng đời và giao thức
Agent luôn là bên mở kết nối tới máy chủ, vì lý do đã nêu ở mục 2.2. Mỗi máy trải qua năm giai đoạn dưới đây (Hình 3.1).

![Hình 3.1. Trình tự kết nối giữa web, máy chủ và agent](hinh/h3_1_trinh_tu_ket_noi.png)

*Hình 3.1. Trình tự kết nối giữa web, máy chủ và agent*

#### 3.1.1. Ghép đôi

1. Cha mẹ bấm tạo mã trên web. Máy chủ sinh mã 8 ký tự bằng bộ sinh ngẫu nhiên an toàn, bỏ các ký tự dễ nhầm là O, 0, I và 1. Mã có hạn 10 phút.
2. Cha mẹ nhập mã trên máy của con. Agent gửi `POST /enroll` gồm mã và tên máy (`device_id`).
3. Máy chủ kiểm mã, ghi máy vào tài khoản cha mẹ, rồi trả về hai token.

Mã chỉ dùng được một lần. Máy chủ kiểm tra và đánh dấu đã dùng trong cùng một câu lệnh, nên hai máy gửi cùng một mã cùng lúc thì chỉ một máy được nhận:

```
UPDATE pairing_codes SET used = 1
WHERE code_hash = ? AND used = 0 AND expires_at > ?
```

Trong cơ sở dữ liệu chỉ có mã băm SHA-256 của mã ghép đôi. Một địa chỉ IP nhập sai 20 lần trong 15 phút thì bị chặn, để không ai dò mã được. Bước này cũng là lúc hệ thống ghi nhận sự đồng ý của cha mẹ theo Nghị định 13/2023: chỉ người đăng nhập được tài khoản cha mẹ mới tạo được mã, và nhật ký ghi lại thời điểm ghép.

Đề nhắc tới device fingerprint. Nhóm dùng tên máy do người cài đặt trong `config.json`, tên trùng thì máy chủ từ chối với lỗi 409. Agent chưa thu thập đặc điểm phần cứng.

#### 3.1.2. Token của máy

Access token hạn 15 phút, đi kèm mọi yêu cầu trong tiêu đề `Authorization: Bearer`. Refresh token hạn 30 ngày, chỉ dùng để xin cặp token mới. Mỗi refresh token dùng đúng một lần: đổi xong thì token cũ bị hủy ngay. Khi cha mẹ gỡ máy, máy chủ hủy mọi token của máy đó và đóng luôn kết nối đang mở.

#### 3.1.3. Nhịp tim và quy tắc

Mỗi 60 giây agent gọi `GET /agent/policy`, gửi kèm phiên bản quy tắc đang áp dụng và số giây đã dùng hôm nay. Máy chủ ghi lại thời điểm này để web biết máy có đang trực tuyến hay không, rồi trả về quy tắc kèm chữ ký:

```
{
  "policy": {
    "policy_version": 7,
    "quota_minutes": {"weekday": 90, "weekend": 150},
    "extra_blocked_domains": ["example.com"],
    "safesearch": true
  },
  "signature": "9f2c..."
}
```

Ví dụ trên đã lược bớt trường. Chữ ký là HMAC-SHA256 tính trên toàn bộ phần `policy`. Hai bên phải đổi JSON ra cùng một chuỗi byte thì chữ ký mới khớp, nên nhóm quy ước: sắp khóa theo bảng chữ cái, không khoảng trắng, mã hóa UTF-8. Agent tính lại chữ ký, khác thì bỏ và giữ quy tắc cũ. Quy tắc có phiên bản nhỏ hơn bản đang dùng cũng bị bỏ qua, để không ai phát lại một quy tắc cũ nới lỏng hơn.

So với đề, nhóm gộp nhịp tim và lấy quy tắc vào một yêu cầu. Quy tắc chỉ vài trăm byte tới vài kilobyte nên gửi lại mỗi phút không đáng kể, và bớt được một bước dễ lỗi. Lệnh chờ không đi theo nhịp tim mà đi qua WebSocket.

#### 3.1.4. Lệnh khẩn qua WebSocket

Nhịp tim 60 giây quá chậm so với yêu cầu 5 giây của lệnh khẩn, nên agent giữ thêm một kết nối WebSocket tới `/ws/agent`. Kết nối mở sẵn, máy chủ có lệnh là đẩy xuống ngay. Agent vẫn là bên mở kết nối và xác thực bằng access token lúc bắt tay.

*Bảng 3.1. Các lệnh khẩn*

| Lệnh | Tác dụng trên máy của trẻ |
|---|---|
| `lock_now` | Khóa máy |
| `add_time` | Cộng 1 đến 240 phút, đồng thời mở khóa nếu cha mẹ đã khóa |
| `wipe_data` | Xóa sự kiện và nhật ký DNS trong bộ đệm của agent |

Máy chủ ghi lệnh vào bảng `commands` trước rồi mới gửi. Lệnh đi qua các trạng thái chờ gửi, đã gửi, đang xử lý, rồi kết thúc ở đã thực hiện hoặc lỗi (Hình 3.2). Trạng thái cuối không bị đổi lại. Máy đang tắt thì lệnh nằm chờ, và được gửi bù ngay khi agent nối lại.

![Hình 3.2. Các trạng thái của một lệnh khẩn](hinh/h3_2_trang_thai_lenh.png)

*Hình 3.2. Các trạng thái của một lệnh khẩn*

Gửi bù có thể khiến một lệnh tới hai lần, ví dụ agent đã cộng giờ nhưng mất mạng trước khi kịp báo. Vì vậy mỗi lệnh có `command_id` riêng và agent nhớ các lệnh đã làm. Gặp lại mã cũ, agent chỉ báo đã xong mà không cộng giờ lần nữa. Lệnh cũng được ký HMAC như quy tắc.

Nút Mở khóa trên web gửi lệnh cộng 1 phút, vì agent mở khóa khi được cộng giờ.

#### 3.1.5. Ngoại tuyến và gửi bù sự kiện

Mất mạng thì agent tiếp tục dùng quy tắc đã lưu, vẫn chặn và vẫn đếm giờ. Sự kiện nằm trong hàng đợi SQLite trên máy trẻ. Có mạng lại, agent gửi `POST /agent/events` theo lô tối đa 100 sự kiện.

Mỗi sự kiện có `event_id` ngẫu nhiên tạo lúc xảy ra. Máy chủ lưu mã băm SHA-256 của tên máy ghép với `event_id` và đặt ràng buộc duy nhất trên cột này. Lô bị gửi lại bao nhiêu lần thì mỗi sự kiện cũng chỉ vào bảng một lần. Trong bài đo ngày 4/12, nhóm tắt máy chủ rồi cho trẻ xin thêm giờ; sau khi máy chủ chạy lại 37 giây, trên máy chủ có đúng một dòng.

Có một trường hợp khó: cha mẹ bấm xóa dữ liệu trong lúc máy của con đang tắt. Khi bật lên, agent sẽ gửi các sự kiện cũ còn trong hàng đợi và dữ liệu vừa xóa sẽ xuất hiện lại. Máy chủ xử lý bằng cách bỏ mọi sự kiện có thời điểm trước lúc bấm xóa, cho tới khi agent báo đã xóa xong.

#### 3.1.6. Khi mất kết nối lâu ngày

Nhóm chọn fail-closed: mất kết nối bao lâu thì quy tắc cũ vẫn giữ nguyên, tức là không có mốc N ngày để quy tắc hết hiệu lực. Nếu chọn fail-open, trẻ chỉ cần ngắt mạng đủ lâu là thoát mọi giới hạn. Cái giá là khi máy chủ hỏng, cha mẹ không cộng giờ từ xa được.

*Bảng 3.2. Mã lỗi và cách agent xử lý*

| Mã | Khi nào | Agent làm gì |
|---|---|---|
| 400 | Mã ghép đôi sai hoặc hết hạn | Báo người cài nhập mã mới |
| 401 | Access token hết hạn hoặc bị thu hồi | Đổi token một lần; vẫn lỗi thì chờ ghép đôi lại và giữ quy tắc cũ |
| 403 | Token của máy khác | Không dùng dữ liệu, ghi nhật ký |
| 409 | Tên máy đã có người đăng ký | Đổi tên máy trong cấu hình |
| 422 | Dữ liệu sai định dạng | Tìm ra sự kiện sai trong lô và bỏ riêng nó |
| 429 | Thử sai quá nhiều lần | Chờ 15 phút |


### 3.2. Máy chủ
Máy chủ viết bằng FastAPI, chạy trên Uvicorn, vừa cung cấp API vừa phục vụ luôn các tệp của trang web. Web và API cùng một địa chỉ nên trình duyệt tự gửi cookie và nhóm không phải mở CORS.

*Bảng 3.3. Các nhóm đường dẫn*

| Ai dùng | Xác thực | Đường dẫn chính |
|---|---|---|
| Cha mẹ | Cookie phiên, mã CSRF khi ghi | `/policy`, `/devices`, `/pairing-codes`, `/devices/{id}/commands`, `/reports/summary`, `/reports/export.csv`, `/audit`, `/child-accounts` |
| Con | Cookie phiên, chỉ đọc | `/child/today`, `/child/audit` |
| Quản trị | Cookie phiên | `/admin/overview`, chỉ có số tổng |
| Agent | Access token | `/agent/policy`, `/agent/events`, `/ws/agent` |
| Chưa đăng nhập | Không | `/register`, `/login`, `/enroll`, `/token/refresh` |

#### 3.2.1. Kiểm tra dữ liệu gửi lên

Mỗi đường dẫn khai báo kiểu dữ liệu bằng Pydantic. Số phút phải từ 0 tới 1440, lịch tuần phải đúng 7 ngày và mỗi ngày 48 ô, loại sự kiện phải thuộc 9 loại của đề. Sai thì FastAPI trả 422 trước khi mã của nhóm chạy. Khi cha mẹ lưu quy tắc, trường nào không gửi lên thì giữ giá trị cũ, nhờ đó mỗi trang web chỉ cần gửi phần mình sửa.

#### 3.2.2. Gửi lệnh tới đúng máy

Máy chủ giữ trong bộ nhớ một danh sách nối tên máy với kết nối WebSocket đang mở. Cha mẹ bấm khóa thì máy chủ kiểm máy có thuộc người này không, ghi lệnh vào bảng, rồi gửi nếu máy đang nối. Kết quả trả về cho web biết lệnh đã đi hay còn chờ, nên trang web nói thật với cha mẹ khi máy của con đang tắt.

Ngày 28/12 nhóm đo 30 lệnh cộng giờ từ máy Mac tới máy Windows qua Wi-Fi và HTTPS, tính từ lúc máy chủ nhận lệnh tới lúc agent báo đã làm. Cả 30 lệnh đều tới nơi: p50 là 135 ms, p95 là 286 ms. Một lệnh mất 2,3 giây, nhóm chưa rõ nguyên nhân, nhưng vẫn dưới mức 5 giây của đề.

Trước đó nhóm đo trên cùng một máy, từ lúc gửi lệnh tới lúc trạng thái máy đổi sang khóa, được 1,06 giây ở p50 và 1,10 giây ở p95. Số này lớn hơn vì gồm cả chu kỳ kiểm tra gần 1 giây của agent.

#### 3.2.3. Báo cáo

Báo cáo gồm số phút theo ngày và theo tuần, 10 ứng dụng dùng nhiều nhất, 10 tên miền, số lần bị chặn và các lần xin thêm giờ. Máy chủ lưu thời gian theo UTC nhưng gom theo ngày Việt Nam, nếu không thì hoạt động trước 7 giờ sáng sẽ bị tính vào hôm trước.

Cha mẹ tải được báo cáo dạng CSV. Ô nào bắt đầu bằng `=`, `+`, `-` hoặc `@` được thêm dấu nháy ở trước, vì Excel sẽ chạy ô đó như công thức. Đây là chỗ trẻ có thể lợi dụng bằng cách đặt tên ứng dụng là một công thức.

#### 3.2.4. Tự xóa sau 90 ngày

Một tác vụ nền chạy khi máy chủ khởi động và lặp lại mỗi 6 giờ. Nó xóa sự kiện, nhật ký, số giờ dùng và lệnh cũ hơn 90 ngày, cùng các phiên, mã ghép đôi và token đã hết hạn.


### 3.3. Agent trên Windows
Agent là phần chạy trên máy của con, viết bằng Python, nằm trong thư mục `agent/`. Nó đếm thời gian dùng máy, đóng ứng dụng bị chặn và lọc tên miền. Cha mẹ đặt quy tắc trên web. Agent hỏi máy chủ mỗi 60 giây, thấy bản mới thì kiểm tra chữ ký, áp dụng rồi lưu vào SQLite. Khi mất mạng, agent dùng tiếp bản đã lưu.

#### 3.3.1. Service và biểu tượng khay

Agent gồm hai chương trình. `agent_service.py` là một Windows Service, tức chương trình Windows tự chạy nền khi bật máy. Nó chạy bằng SYSTEM, tài khoản có quyền cao nhất trên máy, nên theo phân quyền mặc định của Windows thì tài khoản thường của con không tắt được. `tray_ui.py` là biểu tượng ông mặt trời ở khay hệ thống, chạy trong phiên đăng nhập của con với quyền của con.

Nhóm tách làm hai vì Windows đặt mọi service ở phiên 0, một phiên không có màn hình cho người dùng. Trong bản hiện tại, service lấy thời gian không chạm chuột, bàn phím từ Tray UI trong phiên của con. Con tắt được Tray UI, nên service giữ việc chặn và đếm giờ, còn Tray UI lo phần hiển thị và khóa màn hình. Ngày 28/12 nhóm đã cài service trên một máy Windows 10 và chạy được (Hình 4.2). Nhóm chưa thử bằng một tài khoản trẻ riêng (mục 5.4).

Hai chương trình nói chuyện với nhau bằng HTTP tại `127.0.0.1:47800`. Đây là địa chỉ loopback: gói tin quay lại ngay trong máy, không ra card mạng, nên máy khác trong LAN không gọi vào được. Cứ 2 giây, Tray UI gửi `GET /status` kèm số giây con không chạm máy và nhận về trạng thái, thời gian còn lại, thông báo mới. Khi con bấm "Xin thêm giờ", nó gửi `POST /unlock-request`.

Mỗi request phải kèm token, một chuỗi ngẫu nhiên 128 bit mà service tạo lại mỗi lần khởi động và ghi vào file `local_token`. JavaScript của một trang web lạ có thể gửi request tới `127.0.0.1` nhưng không đọc được file trên ổ đĩa, nên không có token và bị trả mã 403. Con thì đọc được file này, vì Tray UI chạy bằng tài khoản của con. Mục 4.2 nói về rủi ro đó.

Nếu Tray UI im lặng quá 15 giây, service coi như nó đã bị tắt và làm ba việc:

- Ngừng ghi trang web và ứng dụng con dùng, vì đề không cho phép theo dõi ẩn.
- Vẫn chặn và vẫn đếm giờ, để tắt biểu tượng không thành cách thoát quy tắc.
- Yêu cầu mở lại Tray UI. Nếu máy đang ở trạng thái khóa thì gọi lệnh khóa Windows. Dưới service SYSTEM, nhóm đã thấy agent tự mở lại Tray UI; nhánh khóa Windows mới kiểm tra bằng test.

Hình 3.3 là popup con thấy khi bấm vào biểu tượng: số phút còn lại, thời gian đã dùng, trang hoặc ứng dụng vừa bị chặn kèm lý do, và tình trạng kết nối máy chủ.

![Hình 3.3. Cửa sổ popup của con](hinh/h3_3_popup.png)

*Hình 3.3. Cửa sổ popup của con*

#### 3.3.2. Đếm giờ (`quota_manager.py`)

Đồng hồ ở góc màn hình có thể bị chỉnh, nên agent đo thời gian bằng đồng hồ đơn điệu (monotonic clock). Loại đồng hồ này giống đồng hồ bấm giờ: chỉ tăng, và không đổi khi ai đó sửa giờ Windows. Mỗi giây agent cộng khoảng thời gian vừa trôi qua vào bộ đếm, tối đa 5 giây một lần, nhờ vậy lúc máy ngủ không bị tính.

Hôm nay là ngày nào, thứ mấy và đang ở ô nào của lịch 7×48 thì agent lấy theo giờ máy chủ. Mỗi nhịp tim 60 giây, agent đọc header `Date` trong phản hồi HTTP làm mốc rồi tính tiếp bằng đồng hồ đơn điệu. Giờ Windows lệch quá 5 phút thì agent ghi cảnh báo và báo cho con. Bộ đếm về 0 khi sang ngày mới theo giờ máy chủ, nên chỉnh đồng hồ Windows tới hay lùi đều không được thêm giờ. Riêng lúc máy khởi động mà chưa có mạng, agent phải tạm dùng giờ Windows.

Con không chạm chuột hay bàn phím từ 5 phút trở lên thì agent ngừng cộng giờ. Năm phút đầu vẫn bị tính, vì phải hết khoảng đó agent mới kết luận con đã rời máy. Bộ đếm được lưu xuống SQLite mỗi 30 giây và khi agent dừng bình thường. Nếu tiến trình bị tắt đột ngột, phần thời gian sau lần lưu gần nhất có thể mất; lần thử ngày 28/12 hụt khoảng 4 giây.

*Bảng 3.4. Agent làm gì trong từng tình huống*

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

Sau khi đóng ứng dụng, agent hiện thông báo kèm lý do (Hình 3.4). Nếu nhận ra bằng SHA-256, thông báo ghi rõ là file đã bị đổi tên.

![Hình 3.4. Thông báo khi ứng dụng bị chặn dù đã đổi tên](hinh/h3_4_thong_bao.png)

*Hình 3.4. Thông báo khi ứng dụng bị chặn dù đã đổi tên*

#### 3.3.4. DNS proxy (`dns_proxy.py`)

Muốn mở một trang, trình duyệt phải hỏi DNS để đổi tên miền thành địa chỉ IP. Khi cài agent, DNS của card mạng được đặt thành `127.0.0.1`, nên câu hỏi đi từ trình duyệt qua Windows tới proxy của agent ở cổng UDP 53. Proxy đọc tên miền trong gói tin rồi xử lý theo một trong ba cách:

1. Miền bị chặn: trả lời NXDOMAIN, mã lỗi DNS nghĩa là "tên miền không tồn tại". Trình duyệt không có địa chỉ IP nên không mở được trang.
2. Trang tìm kiếm của Google, YouTube, Bing: chuyển sang bản SafeSearch.
3. Các miền còn lại: hỏi tiếp DNS thật ở `8.8.8.8` rồi gửi câu trả lời về.

Để chặn cả miền con, proxy bỏ dần từng phần bên trái của tên. Với `a.b.facebook.com`, nó tra lần lượt `a.b.facebook.com`, `b.facebook.com` rồi `facebook.com`. Một luật `facebook.com` vì thế chặn mọi miền con mà không đụng tới `notfacebook.com`.

Danh sách chặn có 232 mục chia thành 6 nhóm: mạng xã hội, trò chơi, người lớn, cờ bạc, mua sắm, phim và video. Cha mẹ bật tắt từng nhóm trên web và thêm được miền riêng. Nhóm người lớn trong bản nộp chỉ có miền mô phỏng dạng `nguoi-lon01.example`, vì đề cấm nộp kèm tên miền thật; cách nạp danh sách thật ghi trong `agent/README.md`. Ngoài 6 nhóm này, agent luôn chặn 46 miền của các dịch vụ giúp đi vòng qua proxy: máy chủ DNS-over-HTTPS, web proxy và VPN.

Cách chia này khác sáu nhóm trong đề (giáo dục, giải trí, mạng xã hội, trò chơi, không phù hợp lứa tuổi, chưa phân loại). Khi đối chiếu, mạng xã hội và trò chơi giữ nguyên; phim và video thuộc giải trí; người lớn và cờ bạc thuộc không phù hợp lứa tuổi; mua sắm không có nhóm tương ứng. Miền không nằm trong danh sách, kể cả trang giáo dục, thì agent không phân loại và vẫn cho mở.

SafeSearch dùng bản ghi CNAME, loại bản ghi nói rằng "tên này là bí danh của tên kia". Khi máy hỏi `www.google.com`, proxy trả lời đó là bí danh của `forcesafesearch.google.com`, và Google tự lọc kết quả ở phía họ. YouTube và Bing cũng có địa chỉ riêng như vậy là `restrict.youtube.com` và `strict.bing.com`.

Mỗi câu trả lời DNS có TTL, số giây máy được phép nhớ nó. Nếu DNS thật cho nhớ 5 phút, một trang vừa bị chặn vẫn vào được cho tới khi hết 5 phút đó. Proxy vì vậy hạ TTL xuống tối đa 30 giây, và agent xóa bộ nhớ DNS của Windows mỗi khi nhận quy tắc mới.

Câu hỏi DNS chỉ có tên miền. Đường dẫn và nội dung trang nằm trong HTTPS đã mã hóa, nên agent không đọc được con xem gì, và cũng không chặn riêng được một video. Kết quả đo nằm ở mục 5.2.

### 3.4. Giao diện web (`dashboard/`)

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

Hình 3.5 đến 3.8 chụp ngày 28/12, dữ liệu do máy Windows chạy thử gửi lên.

![Hình 3.5. Trang Tổng quan của cha mẹ](hinh/h3_5_tong_quan.png)

*Hình 3.5. Trang Tổng quan của cha mẹ*

![Hình 3.6. Trang Báo cáo](hinh/h3_6_bao_cao.png)

*Hình 3.6. Trang Báo cáo*

![Hình 3.7. Góc của con: “Hôm nay em đã dùng gì?”](hinh/h3_7_goc_con.png)

*Hình 3.7. Góc của con: “Hôm nay em đã dùng gì?”*

![Hình 3.8. Giao diện trên điện thoại](hinh/h3_8_dien_thoai.png)

*Hình 3.8. Giao diện trên điện thoại*



## CHƯƠNG 4. BẢO MẬT VÀ QUYỀN RIÊNG TƯ

### 4.1. Đáp ứng bảng F5
Bảng 4.1 trả lời từng hàng của bảng F5 trong đề. Cột bằng chứng ghi tên nhóm kiểm thử trong `tests/` và `agent/`, hoặc hình chụp.

*Bảng 4.1. Đối chiếu yêu cầu F5*

| Hạng mục | Cách làm | Bằng chứng |
|---|---|---|
| Xác thực cha mẹ | Băm Argon2id, mật khẩu từ 10 ký tự. Sai 5 lần thì khóa tài khoản 15 phút, một IP sai 20 lần thì bị chặn 15 phút | Kiểm thử đăng nhập |
| Phiên làm việc | Cookie HttpOnly, SameSite=Lax, Secure khi chạy HTTPS, hạn 12 giờ. Đăng xuất thì xóa phiên trên máy chủ. Mọi thao tác ghi cần mã CSRF | Kiểm thử đăng xuất và CSRF |
| Kênh truyền | TLS 1.2 trở lên, chứng chỉ do CA của nhóm ký. Agent chỉ tin CA này | Kịch bản tích hợp 5, `agent/test_tls.py` |
| Định danh máy | Access token 15 phút, refresh token dùng một lần, gắn với tên máy, bị hủy khi gỡ máy | Kiểm thử token và gỡ máy |
| Dữ liệu lưu trữ | Mã hóa AES-256-GCM địa chỉ IP, giá trị cũ và mới trong nhật ký. Khóa lấy từ biến môi trường. Token và mã ghép đôi chỉ lưu dạng băm | Kiểm thử mã hóa |
| Phân quyền | Ba vai trò. Câu truy vấn nào cũng kèm điều kiện chủ sở hữu | Kiểm thử chỉ xem được máy của mình |
| Đặc quyền cục bộ | Trẻ dùng tài khoản Windows thường, thư mục của agent chỉ SYSTEM và Administrators được ghi | Hình 4.2; chưa thử bằng tài khoản trẻ |
| Mối đe dọa, chống lạm dụng | Xem mục 4.2 và 4.3 | `THREATMODEL.md` |

#### 4.1.1. Cookie cho web, token cho agent

Trình duyệt tự gửi cookie theo mọi yêu cầu, tiện nhưng tạo ra lỗ hổng CSRF: một trang lạ có thể khiến trình duyệt của cha mẹ gửi yêu cầu sửa quy tắc. Vì vậy khi đăng nhập, máy chủ phát thêm một mã CSRF. Trang web của nhóm đọc mã này và gửi trong tiêu đề `X-CSRF-Token`; trang lạ không đọc được cookie của nhóm nên không có mã. Agent dùng token trong tiêu đề, không bị trình duyệt gửi tự động, nên không cần bước này.

#### 4.1.2. Hai lớp bảo vệ khác nhau: TLS và HMAC

TLS bảo vệ dữ liệu trên đường truyền và chứng minh agent đang nói chuyện đúng máy chủ. HMAC bảo vệ chính nội dung quy tắc và lệnh: ai chen được vào giữa, hoặc dựng một máy chủ giả, mà không có khóa thì không tạo được chữ ký đúng. Chữ ký được kiểm lúc agent nhận quy tắc từ máy chủ. Bản quy tắc đã lưu trong bộ đệm được bảo vệ bằng quyền của thư mục: chỉ SYSTEM và Administrators đọc và ghi được.

Nhóm có bằng chứng thật cho lớp này. Ngày 26/12, máy Windows được nạp sai khóa HMAC. Lệnh khóa từ web vẫn tới nơi qua HTTPS nhưng agent từ chối với thông báo “chữ ký HMAC sai”, và nhật ký trên web ghi lệnh không thực hiện được (Hình 4.1). Nạp đúng khóa thì lệnh chạy bình thường.

![Hình 4.1. Nhật ký ngày 26/12: agent từ chối lệnh có chữ ký sai](hinh/h4_1_hmac_sai.png)

*Hình 4.1. Nhật ký ngày 26/12: agent từ chối lệnh có chữ ký sai*

#### 4.1.3. Agent chỉ tin chứng chỉ của nhóm

Máy chủ chạy trong mạng nội bộ nên nhóm tự lập một CA để ký chứng chỉ. Agent chỉ nạp tệp `ca.crt` của nhóm, không dùng danh sách CA có sẵn của Windows. Chứng chỉ do CA khác ký, kể cả CA lớn trên Internet, đều bị từ chối. Cách này ghim theo CA chứ không theo từng chứng chỉ, nhờ đó máy chủ đổi địa chỉ IP thì chỉ phải ký lại chứng chỉ, không phải cài lại agent.

Trình duyệt của cha mẹ sẽ cảnh báo vì không biết CA này. Đề cho phép dùng CA tự ký trong phòng lab. Khi chạy thật thì thay bằng chứng chỉ của một CA công cộng.

#### 4.1.4. Chống xem dữ liệu của nhà khác

Ẩn nút trên giao diện không đủ, vì người dùng có thể tự gửi yêu cầu với tên máy của nhà khác. Mọi câu truy vấn của nhóm đều có điều kiện chủ sở hữu, ví dụ khi gửi lệnh:

```
SELECT device_id FROM devices WHERE device_id = ? AND owner_id = ?
```

Máy của người khác và máy không tồn tại đều nhận lỗi 404 giống nhau, để người dò không biết tên máy nào có thật.

#### 4.1.5. Quyền trên máy của trẻ

Agent được cài thành Windows Service trong `C:\Program Files`. Hình 4.2 cho thấy nhóm Users chỉ có quyền đọc (RX) ở thư mục chương trình và thư mục dữ liệu. Thư mục `private` chứa token chỉ có Administrators và SYSTEM, nên tài khoản thường không đọc được. Nếu tiến trình bị tắt ngang, Windows tự bật lại service; lần thử ngày 28/12 mất 5,7 giây.

![Hình 4.2. Service đang chạy và quyền trên các thư mục của agent](hinh/h4_2_service_quyen.png)

*Hình 4.2. Service đang chạy và quyền trên các thư mục của agent*

#### 4.1.6. Điểm yếu còn lại

- Khóa HMAC dùng chung nên phải nằm trên máy của trẻ. Ai đọc được khóa thì tự ký được quy tắc giả. Hướng sửa là chữ ký khóa công khai như Ed25519: máy của trẻ chỉ giữ khóa để kiểm, không ký được.
- Token chỉ được kiểm lúc mở WebSocket. Kết nối đang mở vẫn dùng được sau khi token hết hạn, trừ trường hợp cha mẹ gỡ máy thì bị đóng ngay.
- Nếu mất mạng đúng lúc đổi refresh token, agent có thể không nhận được token mới và phải ghép đôi lại.


### 4.2. Mô hình mối đe dọa
Nhóm phân tích theo STRIDE, cách chia mối đe dọa thành sáu loại. Bảng 4.2 lấy mỗi loại một ví dụ; bản đầy đủ gồm 10 mối đe dọa nằm ở `docs/THREATMODEL.md`.

*Bảng 4.2. Một số mối đe dọa theo STRIDE*

| Loại | Mối đe dọa | Cách chống |
|---|---|---|
| Giả mạo (S) | Máy lạ trong LAN giả làm máy chủ | HTTPS với TLS 1.2 trở lên, agent chỉ tin CA của nhóm |
| Sửa đổi (T) | Sửa quy tắc trên đường truyền, ví dụ tăng số phút | Máy chủ ký HMAC-SHA256, agent từ chối khi chữ ký sai |
| Chối bỏ (R) | Cha mẹ nói mình không đổi quy tắc | Nhật ký ghi thời điểm, IP, giá trị cũ và mới |
| Lộ thông tin (I) | Đổi `device_id` để xem dữ liệu nhà khác | Mọi truy vấn đều kiểm tra chủ của thiết bị |
| Từ chối dịch vụ (D) | Dò mã ghép đôi liên tục | Mã dùng một lần, hạn 10 phút; một IP sai 20 lần thì bị chặn 15 phút |
| Leo thang quyền (E) | Con sửa file của agent để chạy mã bằng quyền SYSTEM | Cài vào `C:\Program Files`, nơi tài khoản thường chỉ được đọc |

#### 4.2.1. Kịch bản 1: chính con là người tấn công

Con dùng máy hằng ngày nên có nhiều cơ hội vượt chặn nhất. Biện pháp nền là cho con dùng tài khoản Windows thường, loại tài khoản không đổi được giờ máy và DNS của card mạng. Nhóm đã thử một số cách vượt (phụ lục M3, M6):

- Lùi đồng hồ 3 giờ: bộ đếm vẫn tăng, từ 20 lên 72 giây. Chỉnh sang ngày mai: bộ đếm không về 0, từ 85 lên 99 giây.
- Đổi tên ứng dụng bị chặn: agent nhận ra bằng SHA-256 và đóng.
- Sửa file `hosts`: vượt được trên máy thử, vì máy này cho mọi tài khoản ghi file đó. Phải trả quyền về mặc định trước khi dùng.
- Hỏi tên miền qua DNS-over-HTTPS: vượt được ngày 05/12. Nhóm đã thêm danh sách chặn các máy chủ này nhưng chưa thử lại trên trình duyệt.

Nhóm biết một lỗ hổng chưa vá, nằm ở `local_token` (xem thêm mục 5.4). Con đọc được file này, nên một chương trình khác có thể tắt Tray UI rồi dùng token báo với service rằng không ai chạm máy. Nhóm thử mô phỏng ngày 28/12 (`docs/measurements/m3/20261228-tray-gia`): agent ngừng đếm giờ, và khi máy đang ở trạng thái khóa cũng không mở lại Tray UI hay khóa Windows. Trẻ 6 đến 11 tuổi khó tự viết chương trình như vậy, nhưng có thể nhận từ người khác.

#### 4.2.2. Kịch bản 2: sản phẩm bị dùng để theo dõi người lớn

Ai đó có thể cài agent lên máy của vợ, chồng hoặc nhân viên. Nhóm không làm chế độ ẩn. Biểu tượng luôn nằm ở khay hệ thống, và khi nó biến mất quá 15 giây thì agent ngừng ghi trang web, ứng dụng đã dùng, chỉ còn ghi các lần bị chặn. Người bị quản lý xem được dữ liệu về mình và biết ai đã đổi quy tắc. Agent không chụp màn hình, không ghi phím, không lưu đường dẫn trang.

Phần mềm không biết người ngồi trước máy là trẻ em hay người lớn. Người có quyền quản trị và biết lập trình cũng có thể sửa mã nguồn để bỏ biểu tượng. Phần này nhóm chỉ giới hạn được bằng phạm vi sử dụng hợp pháp ở mục 1.4.

### 4.3. Quyền riêng tư và chống lạm dụng

* **Chỉ lưu tối thiểu 7 trường sự kiện:** `ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec`, `policy_id`. Trường `subject` chỉ ghi tên ứng dụng hoặc tên miền, không ghi URL đầy đủ, không chụp màn hình, không đọc tin nhắn hay ghi phím.
* **Thời hạn lưu giữ 90 ngày:** Máy chủ tự động dọn sự kiện cũ quá 90 ngày; ngoài ra phụ huynh có thể chủ động xóa ngay toàn bộ dữ liệu bất cứ lúc nào.
* **Xóa ở cả hai bên:** Khi phụ huynh xác nhận xóa (`DELETE /events`, nhập `XAC NHAN`), máy chủ xóa bảng `events` trên SQLite **và** phát lệnh `wipe_data` qua WebSocket xuống agent (nếu máy con đang tắt, lệnh sẽ chờ và thực thi khi nối lại).
* **Không có chế độ ẩn & minh bạch:** Biểu tượng khay hệ thống luôn hiển thị trên máy trẻ; trẻ có quyền xem báo cáo của mình và nhật ký thay đổi của phụ huynh.
* **Khi biểu tượng khay biến mất:** đề yêu cầu agent tự dừng nếu không hiện được biểu tượng. Nhóm làm khác một phần: quá 15 giây không thấy biểu tượng thì agent ngừng ghi trang web và ứng dụng con dùng, đồng thời mở lại biểu tượng, nhưng vẫn chặn và vẫn đếm giờ. Nếu dừng hẳn, con chỉ cần tắt biểu tượng là thoát mọi quy tắc.
Bảng đặc tả dữ liệu đầy đủ và bản dành cho trẻ đọc nằm tại **`docs/PRIVACY.md`**.



## CHƯƠNG 5. KIỂM THỬ, KẾT QUẢ VÀ HẠN CHẾ

### 5.1. Kiểm thử tự động
Đề yêu cầu ít nhất 15 kiểm thử đơn vị và 5 kịch bản tích hợp. Bảng 5.1 là các bộ kiểm thử nhóm chạy lại ngày 28/12, phần máy chủ trên máy Mac và phần agent trên máy Windows 10.

*Bảng 5.1. Các bộ kiểm thử tự động*

| Bộ kiểm thử | Số lượng | Kiểm gì | Kết quả |
|---|---|---|---|
| `tests/test_server.py` | 97 | Đăng nhập, phân quyền, ghép đôi, token, quy tắc, lệnh, sự kiện, báo cáo, nhật ký, xóa dữ liệu | Đạt (Hình 5.1) |
| `tests/test_tich_hop.py` | 5 | Chạy máy chủ thật rồi gọi qua mạng | Đạt (Hình 5.1) |
| `agent/test_*.py` | 119 | Đếm giờ, lịch, DNS, chứng chỉ, hàng đợi, xóa dữ liệu, đồng hồ | Đạt (Hình 5.2) |
| `tests/test_agent_voi_server.py` | 4 | Agent thật nối với máy chủ thật, chỉ chạy trên Windows | Bỏ qua trên máy Mac |

Năm kịch bản tích hợp gồm:

1. Ghép đôi, nhận quy tắc có chữ ký, gửi sự kiện, rồi cha mẹ và con xem báo cáo.
2. Lệnh khóa tới máy con trong 5 giây.
3. Máy con mất mạng và máy chủ khởi động lại, lệnh vẫn tới đúng một lần.
4. Xóa dữ liệu ở cả hai nơi, sự kiện cũ gửi muộn không xuất hiện lại.
5. Chạy qua HTTPS và WSS; client chỉ tin CA khác thì từ chối máy chủ, và máy chủ từ chối TLS 1.1.

![Hình 5.1. Kiểm thử máy chủ và tích hợp: 102 đạt, 1 tệp bỏ qua](hinh/h5_1_cat2.png)

*Hình 5.1. Kiểm thử máy chủ và tích hợp: 102 đạt, 1 tệp bỏ qua*

![Hình 5.2. Kiểm thử agent trên Windows 10: 119 đạt](hinh/h5_2_pytest_agent.png)

*Hình 5.2. Kiểm thử agent trên Windows 10: 119 đạt*

### 5.2. Nghiệm thu quản lý giờ và lọc nội dung

Nhóm dùng agent thật trên Windows 11, Python 3.14.0 để đo F1 và F2; phần đóng ứng dụng có thử thêm trên máy Windows 10. Script hỏi trạng thái qua HTTP loopback hoặc gửi truy vấn DNS tới cổng thử của proxy. Các kết quả dưới đây lấy từ CSV/TXT trong `docs/measurements/`. Nhóm chưa nghiệm thu bằng tài khoản trẻ riêng.

#### 5.2.1. Quản lý thời gian (F1)

Lần đo ngày 04/12 chạy agent liên tục khoảng một giờ, chưa ghép đôi máy chủ, đặt hạn mức đủ lớn để không khóa giữa chừng. Script báo `idle=0` qua API nội bộ, rồi so `used_sec` với `time.perf_counter()`. Agent đếm 3602 giây trong 3602,1 giây đo, lệch -0,1 giây/giờ, nằm trong yêu cầu ±30 giây/giờ. Vì `used_sec` là số nguyên, từng lần đọc có thể lệch do làm tròn. Nguồn: [kết quả F1](measurements/f1_quota_20261204-152945.txt) và [CSV](measurements/f1_quota_20261204-152945.csv).

*Bảng 5.2. Kết quả nghiệm thu F1*

| Tiêu chí | Cách kiểm tra và kết quả | Mức kết luận |
|---|---|---|
| Sai số đếm giờ ≤ ±30 giây/giờ | Đo liên tục như trên, sai số -0,1 giây/giờ | Đạt trong điều kiện đo |
| Hạn mức ngày thường/cuối tuần, lịch 7×48 | `test_rules.py` kiểm tra chọn hạn mức và khóa khi ngoài lịch | Qua test tự động; cần thử trên tài khoản trẻ |
| Nhắc 10/5/1 phút, ân hạn 60 giây | Test kiểm tra sự kiện nhắc và chuyển từ `grace` sang `locked` | Qua test logic; chưa nghiệm thu thông báo và khóa màn hình thật |
| Không tính khi rảnh tay hoặc máy ngủ | Test kiểm tra tín hiệu idle và bước đồng hồ bị gián đoạn | Qua test logic; cần thử bằng thao tác thật của trẻ |
| Chống đổi giờ Windows sau khi nối máy chủ | Đo M6 ngày 28/12: lùi 3 giờ, bộ đếm 20 → 72 giây; lùi về hôm qua, 72 → 84 giây; tiến sang ngày mai, 85 → 99 giây. Hạn mức giữ 60 phút | Đạt trong phép thử có máy chủ giả gửi giờ thật |
| Giữ bộ đếm khi khởi động lại | Ngày 28/12 tắt ngang agent rồi bật lại: nhịp trước khi tắt báo 2466 giây, bật lại báo 2515 giây, ước tính hụt khoảng 4 giây | Đạt, một lần thử |

Một lượt F1 khác cùng ngày đếm 3209 giây trong khoảng 3602 giây, file tổng hợp ghi không đạt. Ghi chú kèm số đo xác nhận máy ngủ giữa chừng, trong khi đồng hồ chuẩn của script vẫn chạy. Nhóm giữ lại [lượt bị gián đoạn](measurements/f1_quota_20261204-203644.txt) và loại khỏi kết luận sai số khi máy hoạt động liên tục.

Số đo đổi giờ có tại [M6 ngày 28/12](measurements/m6_clock_20261228-105544.txt). Bước tiến sang ngày mai chỉ kéo dài khoảng 3 giây trước khi Windows tự chỉnh lại, theo ghi chú trong [M6 chi tiết](measurements/M6_dong_ho.md). Kết quả này chưa xác nhận trường hợp khởi động agent khi mất mạng và chưa có mốc giờ máy chủ.

#### 5.2.2. Lọc website và ứng dụng (F2)

Nhóm đo lại DNS ngày 28/12 sau khi thay danh sách người lớn bằng miền mô phỏng. Tập thử có 50 miền cần chặn, gồm cả miền con, và 20 miền giáo dục đối chứng. Script gửi truy vấn DNS qua UDP tới proxy, đối chiếu mã trả lời với hành động `block` của agent để tránh tính miền vốn không tồn tại là chặn thành công.

*Bảng 5.3. Kết quả nghiệm thu F2*

| Tiêu chí | Kết quả hoặc bằng chứng | Mức kết luận |
|---|---|---|
| Chặn ≥ 95% tập thử | Chặn 48/50 miền, đạt 96%; còn lọt `agar.io`, `slither.io` | Đạt trên tập tự soạn |
| Tách miền mô phỏng khỏi miền thật | Có 7 miền `.example`; chỉ tính miền thật là 41/43, đạt 95,3% | Chưa kiểm chứng trang người lớn thật |
| Không chặn nhầm miền giáo dục | Chặn nhầm 0/20 | Đạt trên tập đối chứng |
| Chặn cả miền con | Tập đo có `www.facebook.com`, `m.facebook.com`; test kiểm tra tra cứu hậu tố | Có bằng chứng ở mức DNS |
| Danh sách đủ 6 nhóm, ≥ 200 mục | File đo ghi 232 mục trong 6 nhóm; nhóm người lớn là miền mô phỏng | Đủ số mục; cách chia nhóm khác đề (mục 3.3.4) |
| Nhận ứng dụng đổi tên bằng SHA-256 | M3 dùng PING.EXE chép thành `hoc_bai_m3.exe`; AppMonitor đóng tiến trình thật, khớp SHA-256. Lần quét đầu mất 6,37 giây. Ngày 28/12 thử lại bằng `game.exe`: đóng sau 1,0 đến 1,4 giây ở ba lần, có thông báo lý do (Hình 3.4) | Đạt |
| SafeSearch | Có mã xử lý cho Google, YouTube, Bing; tập miền giáo dục lần đo này không đi qua SafeSearch | Chưa nghiệm thu tìm kiếm trên trình duyệt |

Nguồn: [F2 tổng hợp](measurements/f2_block_20261228-101355.txt), [F2 CSV](measurements/f2_block_20261228-101355.csv) và [M3 ứng dụng đổi tên](measurements/m3/20261205-164659/results.json). Tập F2 do Trí và AI soạn, chưa có tập thử chính thức của đề để đối chiếu. Nhóm chưa dùng các kết quả này để kết luận mọi đường truy cập web đều bị chặn; DoH, proxy và các đường vòng đã ghi ở M3 và mục 5.4.

### 5.3. Nghiệm thu báo cáo và điều khiển từ xa
Phần này thử trên hai máy ngày 28/12: máy chủ chạy trên Mac, agent chạy trên một máy Windows 10 Pro, nối nhau qua Wi-Fi bằng HTTPS và WSS. Trước ngày 26/12, máy Windows này chưa có Python, Git và BeDuyAI.

*Bảng 5.4. Kết quả nghiệm thu F3 và F4*

| Tiêu chí | Cách thử và kết quả | Mức kết luận |
|---|---|---|
| Lệnh khẩn dưới 5 giây | 30 lệnh cộng giờ qua Wi-Fi, 30/30 tới nơi. p50 là 135 ms, p95 là 286 ms, chậm nhất 2,3 giây | Đạt |
| Quy tắc mới có tác dụng trong 60 giây | 29 mẫu hợp lệ trên cùng một máy: p95 là 55,9 giây, lâu nhất 56,3 giây | Đạt trên một máy; chưa đo qua Wi-Fi |
| Từ chối lệnh có chữ ký sai | Agent nạp sai khóa thì không khóa máy và báo lỗi về web (Hình 4.1) | Đạt |
| Nhật ký có giờ, IP, giá trị cũ và mới | Kiểm thử `test_every_audit_entry_has_ip` và trang Nhật ký | Đạt |
| Báo cáo thời lượng, số lần chặn, yêu cầu của con | Xem trên dữ liệu máy Windows gửi lên (Hình 3.6) | Đạt |
| Con xem được dữ liệu của mình | Trang “Hôm nay em đã dùng gì?” (Hình 3.7) | Đạt |
| Web dùng được trên điện thoại | Mở trên điện thoại thật (Hình 3.8) | Đạt |
| Xóa dữ liệu ở cả hai nơi | Kịch bản tích hợp 4 và kiểm thử của agent | Qua kiểm thử; chưa thử trên hai máy |

Nhóm cũng thử ba sự cố của mục M5 trên hai máy này:

- **Mất Wi-Fi:** agent vẫn chặn. Có mạng lại, agent tự nối máy chủ sau khoảng 8 giây ở lần đầu và 17 giây ở lần hai.
- **Máy chủ ngừng 2 phút:** agent vẫn chặn, và nối lại khoảng 47 giây sau khi máy chủ được bật lại.
- **Agent bị tắt ngang:** khi chạy dưới dạng service, Windows tự bật lại sau 5,7 giây. Ở lần thử không dùng service, bật lại bằng tay thì bộ đếm chạy tiếp từ số cũ, không về 0.

Con bấm xin thêm giờ một lần lúc mất Wi-Fi và một lần lúc máy chủ ngừng. Cả hai yêu cầu đều lên web sau khi có kết nối, mỗi yêu cầu đúng một lần. Cách đo và số liệu đầy đủ nằm ở phụ lục M4 và M5.

### 5.4. Hạn chế và hướng phát triển

Các hướng sửa nêu dưới đây nhóm chưa làm.

- Con có thể giả làm Tray UI để ngừng đếm giờ và tránh nhánh khóa máy. Phép mô phỏng ngày 28/12 cho thấy khi Tray giả báo rảnh tay thì bộ đếm không tăng; ở trạng thái `locked`, agent không gọi khóa hay mở lại Tray. Phần chặn DNS và ứng dụng nằm riêng trong service. Hướng sửa là service tự xác định việc dùng máy và thực hiện khóa trong phiên người dùng, không dựa vào thông tin do Tray UI gửi.
- DNS proxy chỉ xử lý DNS qua UDP. Phép thử M3 đã đi vòng bằng API DoH và proxy CONNECT; truy cập bằng IP mới xác nhận tới máy chủ, chưa chứng minh mở được trang HTTPS. Chưa thử DoT hoặc VPN thật. Hướng bổ sung là kiểm tra chính sách tắt DoH của trình duyệt và nghiên cứu lọc kết nối bằng WFP.
- Danh sách có đủ số mục nhưng cách chia 6 nhóm còn khác đề (mục 3.3.4). Nhóm người lớn chỉ dùng miền mô phỏng; F2 chưa kiểm chứng nội dung người lớn thật. Cần dùng tập thử được thống nhất và đo lại sau khi cập nhật danh sách.
- Chống đổi giờ còn phụ thuộc mốc giờ máy chủ. Khi agent vừa khởi động mà chưa nối được máy chủ, nó dùng giờ Windows; `ts` của sự kiện cũng còn theo giờ máy. Bộ đếm lưu định kỳ nên bị tắt đột ngột thì mất phần chưa lưu, tối đa 30 giây. Cần thử thêm các trường hợp này trước khi kết luận chống khởi động lại để lấy thêm giờ.
- Phép thử trên hai máy ngày 28/12 còn ít mẫu: mỗi sự cố của M5 chỉ thử một hoặc hai lần. Độ trễ của quy tắc mới chưa đo qua Wi-Fi. Các phép đo lệnh khẩn dừng ở lúc agent báo đã làm, chưa đo thời điểm màn hình Windows khóa thật.
- Quy tắc đã lưu không có ngày hết hạn. Máy con mất kết nối lâu thì vẫn theo quy tắc cũ, và cha mẹ chỉ biết qua trạng thái ngoại tuyến trên web.
- M3 phát hiện tài khoản không nâng quyền ghi được file `hosts` và file agent trong thư mục thử trên ổ D:. Bản cài trong Program Files đã có quyền thư mục đúng (Hình 4.2), nhưng nhóm chưa đăng nhập bằng tài khoản trẻ riêng để thử phá. Khóa HMAC dùng chung còn nằm trên máy trẻ; hướng sau là chữ ký khóa công khai để agent chỉ giữ khóa kiểm tra.
- Báo cáo hoạt động còn tính cả ứng dụng chạy nền và truy vấn DNS nền. Sự kiện chưa gửi được giữ lại kể cả khi quá thời hạn lưu thông thường. Khi xóa dữ liệu lúc agent ngoại tuyến, máy chủ bỏ sự kiện cũ dựa vào giờ của máy con, nên đồng hồ máy con chạy nhanh thì vài sự kiện cũ có thể còn sót. Quy tắc riêng cho từng bé, ngân sách theo nhóm ứng dụng và gỡ cài đặt bằng mật khẩu phụ huynh chưa làm.



## CHƯƠNG 6. PHÂN CÔNG, ĐÓNG GÓP VÀ KHAI BÁO AI

### 6.1. Bảng phân công và tỉ lệ đóng góp

*Bảng 6.1. Phân công và tỉ lệ đóng góp*

| Thành viên | Nhiệm vụ chính | Tỉ lệ đóng góp (%) |
|---|---|---|
| **Lê Khánh Trình** | Máy chủ `server/main.py`, mô hình dữ liệu SQLite, API/WebSocket, bảo mật F5, dựng bản đầu giao diện web, tổng hợp báo cáo `BaoCao.docx`, phụ lục M1, đo M4 và M5 trên hai máy. | *[Chờ chốt]* |
| **Nguyễn Phạm Phước Duy** | Phát triển tiếp giao diện web `dashboard/`, nối API, báo cáo hiển thị, góc của con, `PRIVACY.md`, `AI_USAGE.md`, quay/dựng video demo, phụ trách viết chương 1, 2.1, 2.2, 3.4, 4.3, 5.1, 5.3, chương 6. | *[Chờ chốt]* |
| **Trần Đặng Minh Trí** | Agent Windows (`agent/`), DNS proxy, quản lý quota/ứng dụng, đo lường M2–M6, `THREATMODEL.md` (STRIDE). | *[Chờ chốt]* |

### 6.2. Khai báo sử dụng AI
Xem chi tiết từng thành viên, công cụ, mục đích và cách kiểm chứng tại `docs/AI_USAGE.md`, `server/AI_USAGE.md` và `agent/AI_USAGE.md`.

### 6.3. Tài liệu tham khảo
1. P. Mockapetris, “Domain Names: Implementation and Specification”, RFC 1035, IETF, 1987.
2. H. Krawczyk, M. Bellare, R. Canetti, “HMAC: Keyed-Hashing for Message Authentication”, RFC 2104, IETF, 1997.
3. T. Dierks, E. Rescorla, “The Transport Layer Security (TLS) Protocol Version 1.2”, RFC 5246, IETF, 2008.
4. I. Fette, A. Melnikov, “The WebSocket Protocol”, RFC 6455, IETF, 2011.
5. P. Hoffman, P. McManus, “DNS Queries over HTTPS (DoH)”, RFC 8484, IETF, 2018.
6. A. Biryukov, D. Dinu, D. Khovratovich, S. Josefsson, “Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications”, RFC 9106, IETF, 2021.
7. Chính phủ, Nghị định 13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân, 2023.
8. OWASP, Application Security Verification Standard (ASVS).
9. FastAPI, tài liệu chính thức, fastapi.tiangolo.com.
