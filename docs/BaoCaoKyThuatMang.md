# PHỤ LỤC BÁO CÁO KỸ THUẬT MẠNG (M1 – M6)

**Đồ án:** BeDuyAI (OpenGuard Kids)  
**Tài liệu này đáp ứng 6 hạng mục bắt buộc tại mục 6 của đề bài (`DoAn01.pdf`).**

---

## M1. Sơ đồ luồng gói tin (Packet Flow)

### 1.1. Đường đi của gói tin khi trẻ truy cập một trang web bị chặn
1. **Trình duyệt (Browser):** Trẻ nhập tên miền (ví dụ `roblox.com`) vào thanh địa chỉ. Trình duyệt kiểm tra bộ nhớ đệm (browser cache) và yêu cầu hệ điều hành phân giải tên miền.
2. **Stub Resolver của Windows:** Kiểm tra file `hosts` và DNS cache cục bộ; nếu chưa có, gửi bản tin **DNS Query (UDP, Port đích 53)** tới DNS server được cấu hình trên card mạng là `127.0.0.1` (loopback).
3. **DNS Proxy của Agent (`agent/dns_proxy.py`):** Lắng nghe truy vấn DNS tại cổng 53 (hoặc cổng cấu hình thử nghiệm), giải mã phần tên miền (`QNAME`), đối chiếu với danh sách tên miền/tên miền con bị chặn (`blocked_domains.json` + danh sách từ Server).
4. **Phản hồi khi bị chặn:**
   * Agent **không chuyển tiếp** truy vấn ra DNS ngoài (`8.8.8.8`), mà tạo ngay bản tin **DNS Response** với mã phản hồi **`RCODE = 3` (`NXDOMAIN`)** trả về cho Stub Resolver → Trình duyệt báo không tìm thấy trang.
   * Đồng thời ghi nhận sự kiện `blocked_domain` vào hàng đợi để gửi lên Server qua `POST /agent/events` và hiển thị thông báo minh bạch cho trẻ.
5. **Phản hồi khi được phép:** Agent chuyển tiếp truy vấn tới DNS thượng nguồn (ví dụ `8.8.8.8:53` qua UDP), nhận địa chỉ IP (`RCODE = 0`) và trả về cho trình duyệt để thiết lập kết nối TCP/HTTPS tới web đích.

### 1.2. Minh họa Wireshark
*(Nhóm bổ sung: Chụp ảnh màn hình Wireshark bắt trên Loopback/Adapter hiển thị cặp gói tin `Standard query 0x... A <domain-bi-chan>` và `Standard query response ... No such name (NXDOMAIN)`)*

---

## M2. So sánh các phương án chặn website

| Tiêu chí | Tệp `hosts` | **DNS Proxy cục bộ (Chọn)** | Proxy HTTP(S) cục bộ | Bộ lọc WFP (Windows Filtering Platform) |
|---|---|---|---|---|
| **Độ chính xác** | Thấp (không hỗ trợ wildcard `*.domain.com`, phải liệt kê từng subdomain). | **Cao** theo tên miền & toàn bộ tên miền con (tra cứu hậu tố). | Rất cao (lọc được cả đường dẫn URL chi tiết). | Cao theo IP/Port, khó lọc theo tên miền thuần túy nếu không phân giải/inspect SNI. |
| **Khả năng chặn HTTPS** | Chặn ở tầng phân giải tên miền (trước khi mở TLS), không cần giải mã HTTPS. | **Tốt** (chặn trước khi kết nối TLS), không cần cài chứng chỉ MITM. | Phải cài Root CA tự ký để giải mã TLS (MITM), dễ lỗi HSTS/certificate pinning. | Chặn được ở tầng kernel, nhưng cần phân tích TLS ClientHello (SNI) nếu lọc theo tên miền. |
| **Chi phí hiện thực** | Rất thấp (sửa file text). | **Trung bình** (lập trình UDP socket xử lý gói DNS chuẩn RFC 1035). | Cao (xử lý HTTP CONNECT, TLS termination, chứng chỉ). | Rất cao (viết driver/C++ Win32 API phức tạp). |
| **Khả năng bị vượt** | Dễ bị vượt nếu người dùng đổi DNS/dùng DoH hoặc dùng trình duyệt cache. | Có thể bị vượt nếu đổi DNS thủ công hoặc bật DoH (cần chặn DoH/khóa DNS). | Khó vượt hơn nếu ép proxy hệ thống, nhưng app ngoài không theo proxy vẫn lọt. | Khó vượt nhất (chặn ở tầng mạng/kernel). |
| **Ảnh hưởng hiệu năng** | Không đáng kể. | **Rất thấp** (chỉ xử lý gói DNS nhỏ vài trăm byte, không đi qua luồng video/tải file). | Cao (toàn bộ lưu lượng HTTP/HTTPS đi qua proxy). | Thấp nếu tối ưu tốt trong kernel. |

**Lý do chọn DNS Proxy cục bộ làm phương án chính:** Cân bằng tốt nhất giữa độ chính xác (hỗ trợ chặn toàn bộ tên miền con), không cần can thiệp giải mã HTTPS (giữ nguyên tính riêng tư và không gây lỗi chứng chỉ trình duyệt), chi phí hiện thực phù hợp bằng Python (`socket` UDP) và độ trễ cực thấp trên lưu lượng thực tế.

---

## M3. Phân tích đường vòng (Bypass Techniques)

*(Nhóm bổ sung kết quả thử nghiệm thực tế cho ít nhất 7 kỹ thuật dưới đây)*

| # | Kỹ thuật vượt rào | Mô tả cách trẻ thực hiện | Kết quả thử nghiệm thực tế | Biện pháp đối phó / Lý do chấp nhận rủi ro |
|---|---|---|---|---|
| 1 | **Đổi DNS thủ công** | Vào Network Settings của Windows đổi DNS từ `127.0.0.1` sang `8.8.8.8`. | *[Nhóm điền kết quả]* | Tài khoản trẻ không thuộc nhóm Administrators nên không sửa được cấu hình card mạng; hoặc chặn cổng 53 ra ngoài bằng Firewall. |
| 2 | **DNS-over-HTTPS (DoH)** | Bật Secure DNS trong Chrome/Edge để gửi truy vấn DNS qua HTTPS port 443. | *[Nhóm điền kết quả]* | Trả `NXDOMAIN` cho tên miền canary (`use-application-dns.net`), chặn danh sách điểm cuối DoH phổ biến và cấu hình chính sách trình duyệt. |
| 3 | **DNS-over-TLS (DoT)** | Dùng phần mềm/cấu hình gửi DNS qua TLS port 853. | *[Nhóm điền kết quả]* | Chặn kết nối ra port `853` (TCP) ở Windows Firewall đối với tài khoản chuẩn. |
| 4 | **VPN / Proxy công cộng** | Cài ứng dụng VPN hoặc extension Proxy trên trình duyệt. | *[Nhóm điền kết quả]* | Chặn tên miền/ứng dụng VPN phổ biến trong `blocked_domains`/`blocked_apps`; tài khoản Standard User không cài được driver VPN. |
| 5 | **Truy cập trực tiếp bằng IP** | Gõ thẳng địa chỉ IP (ví dụ `http://1.2.3.4`) để bỏ qua DNS. | *[Nhóm điền kết quả]* | Chấp nhận giới hạn đối với DNS Proxy thuần (vì không qua bước phân giải tên miền), hoặc kết hợp chặn IP biết trước ở Firewall. |
| 6 | **Đổi tên tệp thực thi `.exe`** | Đổi `notepad.exe` thành `game.exe` hoặc ngược lại để né chặn ứng dụng. | *[Nhóm điền kết quả]* | `app_monitor.py` đối chiếu kèm **mã băm SHA-256** của tệp thực thi, không chỉ dựa vào tên tiến trình. |
| 7 | **Kết thúc tiến trình Agent** | Mở Task Manager bấm End Task tiến trình của Agent. | *[Nhóm điền kết quả]* | Agent chạy dưới quyền `LocalSystem` (Windows Service), tài khoản trẻ (Standard User) không có quyền dừng Service; cấu hình Recovery tự khởi động lại. |
| 8 | **Safe Mode / USB Boot / Tài khoản khác** | Khởi động Windows vào Safe Mode hoặc tạo user khác. | *[Nhóm điền kết quả]* | Khóa quyền Administrator, đặt mật khẩu BIOS/UEFI và tắt quyền tạo user mới (nằm ngoài phạm vi phần mềm, thuộc cấu hình OS). |

---

## M4. Đo hiệu năng (Performance Measurements)

Số liệu thực tế được đo trên máy thật (`Windows-11-10.0.26300-SP0`, Python `3.14.0`, 16 luồng CPU, RAM 63.4 GB) bằng các script `agent/measure_dns.py` và `agent/measure_resources.py` (lưu tại `docs/measurements/`).

### 4.1. Độ trễ phân giải DNS (`m4_dns_20261204-125157.txt`)
* **Phương pháp đo:** So sánh truy vấn trực tiếp tới `8.8.8.8:53` (`direct`) và truy vấn đi qua DNS Proxy của Agent (`127.0.0.1:51429`, UDP, IPv4) với 20 tên miền được phép (5 vòng = 100 mẫu) và 10 tên miền bị chặn (5 vòng = 50 mẫu). Cache `8.8.8.8` đã được làm nóng trước khi đo.

| Điều kiện | Số mẫu (`n`) | Mất gói | Min (ms) | p50 (ms) | p95 (ms) | Max (ms) | Trung bình (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `direct` (trực tiếp `8.8.8.8`) | 99 | 1 | 24.61 | 45.75 | 88.69 | 202.17 | 52.53 |
| `via_agent` (miền được phép) | 100 | 0 | 31.80 | 47.06 | 97.85 | 1172.19 | 69.09 |
| `via_agent_blocked` (miền bị chặn) | 50 | 0 | 1.66 | 1.91 | 13.78 | 48.25 | 4.73 |

* **Nhận xét:**
  * Agent chỉ làm tăng độ trễ ở mức rất nhỏ: **p50 tăng +1.31 ms**, **p95 tăng +9.16 ms** so với truy vấn trực tiếp.
  * Đối với tên miền bị chặn, Agent phản hồi `NXDOMAIN` ngay tại máy cục bộ với trung vị **p50 = 1.91 ms** (nhanh hơn nhiều lần so với ra Internet).
  * Độ chính xác mã phản hồi: **0 lỗi** (0 trường hợp sai `RCODE 0` / `RCODE 3`).

### 4.2. Tài nguyên CPU và RAM của Agent (`m4_resources_20261204-130619.txt`)
* **Phương pháp đo:** Lấy 60 mẫu mỗi pha (1 mẫu/giây) ở trạng thái rảnh (`idle`) và trạng thái có tải DNS (`load`: 612 truy vấn DNS trong 60 giây, ~10 truy vấn/giây). Ghi chú: `CPU%` theo chuẩn 100% = 1 lõi đầy.

| Pha | Số mẫu (`n`) | CPU p50 | CPU p95 | CPU max | RAM p50 | RAM max | Số luồng |
|---|---:|---:|---:|---:|---:|---:|---:|
| `idle` (lúc rảnh) | 60 | 0.75% | 1.50% | 4.60% | 38.9 MB | 39.4 MB | 14 |
| `load` (tải ~10 DNS/s) | 60 | 3.10% | 9.20% | 13.80% | 39.1 MB | 39.4 MB | 13 |

* **Nhận xét:** Mức tiêu thụ tài nguyên rất nhẹ (~39 MB RAM ổn định, CPU trung vị < 1% khi rảnh và ~3.1% trên 1 lõi khi chịu tải liên tục).

### 4.3. Độ trễ áp dụng chính sách từ Dashboard đến máy trẻ
*(Nhóm bổ sung: Kết quả đo 30 mẫu thời gian từ lúc bấm `PUT /policy` trên Dashboard đến lúc Agent nhận và áp dụng xong `policy_version` mới qua nhịp tim / WebSocket)*

---

## M5. Khả năng chịu lỗi (Fault Tolerance)

*(Nhóm bổ sung kết quả quan sát thực tế và thời gian phục hồi cho 3 kịch bản)*

| Kịch bản sự cố | Hành vi mong đợi | Hành vi thực tế quan sát được | Thời gian phục hồi |
|---|---|---|---|
| **1. Mất kết nối mạng** | Agent tiếp tục áp dụng chính sách trong `local_cache.py`, tiếp tục đếm giờ và lưu sự kiện vào hàng đợi `offline_handler.py`; khi có mạng đồng bộ theo lô không trùng lặp. | *[Nhóm điền kết quả kiểm thử thực tế]* | *[Nhóm điền]* |
| **2. Máy chủ ngừng hoạt động** | Agent không crash khi `GET /agent/policy` hoặc `POST /agent/events` lỗi kết nối; giữ nguyên chính sách đệm và thử lại theo chu kỳ. | *[Nhóm điền kết quả kiểm thử thực tế]* | *[Nhóm điền]* |
| **3. Agent bị kết thúc bất ngờ** | Windows Service Control Manager (SCM) tự động khởi động lại Service; dữ liệu hàng đợi và bộ đếm không bị mất nhờ lưu SQLite cục bộ. | *[Nhóm điền kết quả kiểm thử thực tế]* | *[Nhóm điền]* |

---

## M6. Đồng bộ thời gian & Chống chỉnh đồng hồ

* **Cơ chế chống lùi đồng hồ hệ thống:**
  * Bộ đếm thời gian sử dụng (`quota_manager.py`) dựa trên **đồng hồ đơn điệu (*monotonic clock* — `time.monotonic()`)** của hệ điều hành thay vì `time.time()` (wall-clock), nên việc trẻ chỉnh lùi giờ hệ thống Windows không làm tăng ngược lại thời gian đã dùng.
  * Mỗi 60 giây, Agent đọc giờ máy chủ ở header `Date` của HTTP response khi gọi `GET /agent/policy`. Ngày, thứ và ô lịch 7×48 tính từ mốc này cộng với thời gian monotonic đã trôi qua, theo UTC+7. Giờ Windows chỉ dùng khi Agent vừa khởi động và chưa nối được máy chủ.
  * **Ngưỡng cảnh báo:** giờ Windows lệch giờ máy chủ quá 5 phút thì Agent ghi cảnh báo vào log và báo cho trẻ trên Tray UI.

* **Kết quả đo ngày 28/12** (`measure_clock.py`, Agent thật, đổi giờ Windows bằng `Set-Date`, máy chủ giả gửi giờ thật):

| Thay đổi giờ Windows | Bộ đếm (giây) | Hạn mức | Kết luận |
|---|---|---|---|
| Lùi 3 giờ, dùng 50 giây | 20 → 72 | 60 phút | Vẫn đếm tiếp; Agent cảnh báo lệch -10800 giây |
| Lùi về hôm qua (Chủ nhật), dùng 10 giây | 72 → 84 | 60 phút | Không về 0, không được hạn mức cuối tuần |
| Tiến sang ngày mai (khoảng 3 giây, sau đó Windows tự chỉnh lại) | 85 → 99 | 60 phút | Không về 0, không được hạn mức mới |

* **Hạn chế:** khởi động máy khi không có mạng thì Agent phải tin giờ Windows. Header `Date` không có chữ ký HMAC, nên cần HTTPS để máy khác trong LAN không sửa được. Chi tiết: `docs/measurements/M6_dong_ho.md`.
