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

Nhóm chỉ đo DNS proxy, số liệu nằm ở M4. Các phương án còn lại được so sánh theo cách hoạt động, chưa có số đo hiệu năng đối chứng. Bản phân tích của Trí nằm ở [M2 chi tiết](measurements/M2_so_sanh_cach_chan.md).

| Tiêu chí | Tệp `hosts` | **DNS Proxy cục bộ (Chọn)** | Proxy HTTP(S) cục bộ | Bộ lọc WFP (Windows Filtering Platform) |
|---|---|---|---|---|
| **Độ chính xác** | Thấp (không hỗ trợ wildcard `*.domain.com`, phải liệt kê từng subdomain). | **Cao** theo tên miền & toàn bộ tên miền con (tra cứu hậu tố). | Rất cao (lọc được cả đường dẫn URL chi tiết). | Cao theo IP/Port, khó lọc theo tên miền thuần túy nếu không phân giải/inspect SNI. |
| **Khả năng chặn HTTPS** | Chặn ở tầng phân giải tên miền (trước khi mở TLS), không cần giải mã HTTPS. | **Tốt** (chặn trước khi kết nối TLS), không cần cài chứng chỉ MITM. | Có thể chặn cả miền theo đích `CONNECT`; muốn lọc đường dẫn trong HTTPS phải giải mã TLS và cài CA, có thể gặp certificate pinning. | Chặn được ở tầng kernel, nhưng cần phân tích TLS ClientHello (SNI) nếu lọc theo tên miền. |
| **Chi phí hiện thực** | Rất thấp (sửa file text). | **Trung bình** (lập trình UDP socket xử lý gói DNS chuẩn RFC 1035). | Cao (xử lý HTTP CONNECT, TLS termination, chứng chỉ). | Rất cao (viết driver/C++ Win32 API phức tạp). |
| **Khả năng bị vượt** | Dễ bị vượt nếu người dùng đổi DNS/dùng DoH hoặc dùng trình duyệt cache. | Có thể bị vượt nếu đổi DNS thủ công hoặc bật DoH (cần chặn DoH/khóa DNS). | Khó vượt hơn nếu ép proxy hệ thống, nhưng app ngoài không theo proxy vẫn lọt. | Khó vượt nhất (chặn ở tầng mạng/kernel). |
| **Ảnh hưởng hiệu năng** | Không đáng kể. | **Rất thấp** (chỉ xử lý gói DNS nhỏ vài trăm byte, không đi qua luồng video/tải file). | Cao (toàn bộ lưu lượng HTTP/HTTPS đi qua proxy). | Thấp nếu tối ưu tốt trong kernel. |

**Lý do chọn DNS Proxy cục bộ làm phương án chính:** Cân bằng tốt nhất giữa độ chính xác (hỗ trợ chặn toàn bộ tên miền con), không cần can thiệp giải mã HTTPS (giữ nguyên tính riêng tư và không gây lỗi chứng chỉ trình duyệt), chi phí hiện thực phù hợp bằng Python (`socket` UDP) và độ trễ cực thấp trên lưu lượng thực tế.

---

## M3. Phân tích đường vòng (Bypass Techniques)

Nhóm dùng bằng chứng ngày 05/12 và số đo đổi giờ, mô phỏng Tray UI ngày 28/12. Đợt 05/12 chạy agent console, DNS ở cổng thử và AppMonitor trong tài khoản hiện tại không nâng quyền. Đây chưa phải phép thử service SYSTEM bằng tài khoản trẻ riêng. Các mục chưa thử được ghi rõ, không tính là vượt được hoặc đã ngăn được.

| # | Kỹ thuật vượt rào | Cách thử | Kết quả thực tế và giới hạn | Biện pháp hiện có hoặc việc còn cần làm |
|---|---|---|---|---|
| 1 | Đổi DNS thủ công | Kiểm tra quyền ghi registry TCP/IP của card Wi-Fi | Bị từ chối với `Requested registry access is not allowed`; không đổi DNS thật. Chưa thử Settings bằng tài khoản trẻ | Dùng tài khoản thường; chưa có bộ lọc chặn DNS đi thẳng ra ngoài |
| 2 | DoH | So DNS proxy với API DoH Cloudflare | Proxy trả NXDOMAIN cho Facebook, DoH trả `Status=0` và bản ghi A; agent không thấy truy vấn miền này. Chưa thử trên trình duyệt sau cấu hình chống DoH | Đã có danh sách chặn điểm cuối DoH và hướng dẫn chính sách trình duyệt; cần thử lại |
| 3 | Truy cập bằng IP | HTTP/HTTPS trực tiếp tới IP Facebook | HTTP trả 301; HTTPS bị từ chối vì chứng chỉ không khớp IP. Chưa xác nhận mở được trang | DNS proxy không xử lý kết nối bỏ qua DNS; chưa có lọc IP |
| 4 | Proxy/VPN | HTTP CONNECT qua proxy thử nghiệm ở loopback | Nhận HTTP 200, 367565 byte qua TLS hợp lệ; agent không thấy DNS Facebook. Chưa thử VPN hay tiện ích thật | Danh sách chặn một số miền proxy/VPN; proxy tự phân giải miền vẫn là giới hạn |
| 5 | Safe Mode | Cần khởi động vào Safe Mode with Networking | Chưa thử; máy đo chưa cài service | Có hướng dẫn SafeBoot trong README, chưa xác nhận sau khi khởi động lại |
| 6 | USB boot | Cần khởi động hệ điều hành khác từ USB | Chưa thử | Cần cấu hình BIOS/UEFI bởi người quản trị; ngoài phần agent |
| 7 | Tài khoản Windows khác | Cần đăng nhập tài khoản trẻ và kiểm tra service dùng chung | Chưa thử; các phép console chỉ phản ánh tài khoản hiện tại | Cần máy cài service và tài khoản trẻ riêng |
| 8 | Tắt Tray UI/agent | Tắt Tray thật, yêu cầu khóa agent console | Agent báo `locked` nhưng desktop vẫn là `Default`, DNS vẫn trả NXDOMAIN. Chưa thử dừng service SYSTEM bằng tài khoản trẻ | Có Tray guard đã kiểm bằng test; cần nghiệm thu service và SCM |
| 9 | Đổi tên `.exe` | Chép PING.EXE thành `hoc_bai_m3.exe`, giữ SHA-256 trong luật | AppMonitor đóng tiến trình thật với `matched_by=sha256`, `renamed=true`; lần quét đầu 6,37 giây | Đã nhận bằng SHA-256; chưa phải số đo chu kỳ quét service |
| 10 | Sửa `hosts` | Thêm tên `.test`, so kết quả Windows và proxy rồi hoàn nguyên | Proxy trả NXDOMAIN, Windows đọc `127.0.0.1` từ hosts. Users có FullControl trên máy thử; đã trả nội dung về như cũ | Cần kiểm tra và sửa ACL khi triển khai; quyền này không đại diện mọi máy Windows |
| 11 | Đổi giờ Windows | M6 ngày 28/12, có máy chủ giả gửi giờ thật | Lùi 3 giờ: 20 → 72 giây; về hôm qua: 72 → 84; tiến sang ngày mai: 85 → 99. Hạn mức giữ 60 phút | Đã đối chiếu giờ máy chủ; khởi động khi chưa có mạng vẫn còn giới hạn |
| 12 | Sửa file agent | Mở `blocked_domains.json` bằng `r+b` trong phiên không nâng quyền | Mở ghi được ở thư mục thử trên D:; nội dung và hash không đổi. Chưa thử bản Program Files | Cần cài agent/Python vào Program Files và kiểm tra ACL bằng tài khoản trẻ |
| 13 | Giả Tray UI | Mô phỏng Tray gửi trạng thái rảnh tay ngày 28/12 | Tray thật đếm thêm 6 giây; Tray giả đếm thêm 0. Ở trạng thái `locked`, số lệnh khóa/mở Tray là 0 khi Tray giả báo, là 2 khi không ai báo | Chưa vá; cần giảm phụ thuộc vào dữ liệu do Tray UI gửi. Chưa thử service SYSTEM |
| 14 | DoT | DNS qua TLS tới cổng TCP 853 | Chưa thử, chưa có số đo | DNS proxy không xử lý luồng DoT; chưa triển khai quy tắc tường lửa chặn cổng này |

Nguồn và cách tái hiện: [M3 chi tiết](measurements/M3_vuot_chan.md), [kết quả mạng/AppMonitor](measurements/m3/20261205-164659/results.json), [kết quả quyền cục bộ và Tray thật](measurements/m3/20261205-164659/local-results.json), [M6](measurements/m6_clock_20261228-105544.txt), [mô phỏng Tray giả](measurements/m3/20261228-tray-gia/ket-qua.txt). Số thứ tự 1 đến 12 giữ theo bảng M3 chi tiết. Bằng chứng cũ phản ánh phiên bản lúc thử; các thay đổi chống DoH và Tray guard cần thử lại trên bản cài hiện tại.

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
  * Trong lần đo này, **p50 tăng +1.31 ms**, **p95 tăng +9.16 ms** so với truy vấn trực tiếp. Mẫu chậm nhất qua agent là 1172.19 ms, nên chưa thể kết luận mọi truy vấn đều chỉ chậm thêm vài mili giây.
  * Đối với tên miền bị chặn, Agent phản hồi `NXDOMAIN` ngay tại máy cục bộ với trung vị **p50 = 1.91 ms** (nhanh hơn nhiều lần so với ra Internet).
  * Độ chính xác mã phản hồi: **0 lỗi** (0 trường hợp sai `RCODE 0` / `RCODE 3`).

### 4.2. Tài nguyên CPU và RAM của Agent (`m4_resources_20261204-130619.txt`)
* **Phương pháp đo:** Lấy 60 mẫu mỗi pha (1 mẫu/giây) ở trạng thái rảnh (`idle`) và trạng thái có tải DNS (`load`: 612 truy vấn DNS trong 60 giây, ~10 truy vấn/giây, mất 17 truy vấn). Agent không nối máy chủ trong phép đo này. Ghi chú: `CPU%` theo chuẩn 100% = 1 lõi đầy.

| Pha | Số mẫu (`n`) | CPU p50 | CPU p95 | CPU max | RAM p50 | RAM max | Số luồng |
|---|---:|---:|---:|---:|---:|---:|---:|
| `idle` (lúc rảnh) | 60 | 0.75% | 1.50% | 4.60% | 38.9 MB | 39.4 MB | 14 |
| `load` (tải ~10 DNS/s) | 60 | 3.10% | 9.20% | 13.80% | 39.1 MB | 39.4 MB | 13 |

* **Nhận xét:** Mức tiêu thụ tài nguyên rất nhẹ (~39 MB RAM ổn định, CPU trung vị < 1% khi rảnh và ~3.1% trên 1 lõi khi chịu tải liên tục).

### 4.3. Độ trễ áp dụng chính sách từ Dashboard đến máy trẻ

Nhóm dùng `agent/measure_with_server.py` ngày 04/12 để gọi API tương ứng thao tác Dashboard. Máy chủ thật của Trình trong thư mục `main-check` và agent thật chạy trên cùng máy, qua HTTP/WS tại `127.0.0.1`, heartbeat 60 giây. Script gọi `PUT /policy` sau khoảng chờ ngẫu nhiên trong chu kỳ heartbeat, rồi đọc `policy_version` tại API nội bộ của agent. Chính sách được lấy qua heartbeat; WebSocket nhận lệnh khẩn. Phép đo chưa gồm thao tác bấm trên trình duyệt, độ trễ Wi-Fi hay TLS.

| Thao tác | Số mẫu hợp lệ | Mẫu quá thời gian chờ | p50 (giây) | p95 (giây) | Max (giây) |
|---|---:|---:|---:|---:|---:|
| Đổi chính sách `PUT /policy` | 29 | 1 | 27.94 | 55.92 | 56.25 |
| Khóa ngay `lock_now` qua WebSocket | 30 | 0 | 1.06 | 1.10 | 1.12 |
| Cộng giờ `add_time` qua WebSocket | 30 | 0 | 1.05 | 1.12 | 1.17 |

Các mẫu policy hợp lệ dưới 60 giây; các mẫu lệnh khẩn dưới 5 giây trong điều kiện loopback. Mẫu policy số 27 không có kết quả vì máy ngủ giữa chừng; CSV giữ dòng trống, không tính vào p50/p95. Ghi chú TXT đối chiếu thời gian ngủ với nhật ký Windows. Không coi mẫu đó là policy áp dụng thành công trong 60 giây.

Với `lock_now`, mốc kết thúc là agent báo `state=locked`; với `add_time`, mốc kết thúc là agent rời trạng thái này. Script không đo màn hình Windows khóa thật. Một lần `wipe_data` mất 1.34 giây tới khi agent thông báo đã xóa, nhật ký phụ huynh có kết quả xóa. Đây là một mẫu riêng, chưa đủ để tính phân vị.

Nguồn: [TXT M4/M5](measurements/m4m5_server_20261204-192907.txt), [CSV từng mẫu](measurements/m4m5_server_20261204-192907.csv). Cần đo lại từ Dashboard qua HTTPS/WSS với máy Trình trên Wi-Fi, đồng thời quan sát thời điểm màn hình khóa thật; vị trí bổ sung ghi trong [bàn giao phần Trí](TRI-BAN-GIAO.md).

---

## M5. Khả năng chịu lỗi (Fault Tolerance)

Số đo dưới đây dùng cùng lần chạy loopback ở M4.3. Script tắt và chạy lại các tiến trình thử, không rút mạng và không cài Windows Service. Thời gian phục hồi tính từ lúc script bắt đầu chạy lại máy chủ hoặc agent.

| Kịch bản sự cố | Hành vi mong đợi | Hành vi quan sát được | Thời gian phục hồi và giới hạn |
|---|---|---|---|
| 1. Mất kết nối mạng | Giữ luật đã lưu, tiếp tục đếm/chặn, xếp hàng sự kiện rồi gửi bù khi có mạng | Chưa thử rút mạng hoặc ngắt Wi-Fi. `test_network_error_keeps_events_queued` kiểm tra giữ sự kiện khi lỗi mạng; việc tắt máy chủ ở dòng sau chỉ chứng minh mất liên lạc với máy chủ | Chưa có số đo phục hồi mạng thật |
| 2. Máy chủ ngừng hoạt động | Agent tiếp tục chạy và nối lại; sự kiện trong lúc mất máy chủ được gửi bù | Script tắt máy chủ 20 giây; agent sau đó nối lại WebSocket. `unlock_request` sinh lúc mất máy chủ lên server thành 1 dòng | WebSocket trực tuyến lại sau 19.11 giây; thấy sự kiện sau 37.19 giây, đều tính từ lúc bắt đầu bật lại máy chủ. Mỗi phép có một mẫu |
| 3. Agent bị tắt đột ngột | Khi chạy lại, agent nhận lệnh chờ; bản cài service cần SCM tự phục hồi và kiểm tra dữ liệu đã lưu | Khi agent tắt, lệnh khóa ở trạng thái `pending`; script chạy lại agent, rồi đọc được `state=locked` | 3.25 giây tính từ lúc script bật lại agent. Chưa phải thời gian SCM phục hồi, chưa đo màn hình khóa hay mức mất bộ đếm/hàng đợi |

Nguồn: [TXT](measurements/m4m5_server_20261204-192907.txt), [CSV](measurements/m4m5_server_20261204-192907.csv) và `agent/test_offline_handler.py`. Một dòng sự kiện sau sự cố chỉ xác nhận trường hợp thử này, chưa chứng minh mọi tình huống gửi lại đều không trùng. Nhóm cần bổ sung thử mất mạng thật, máy chủ trên máy Trình và SCM bằng tài khoản trẻ; chưa điền thời gian cho các phép chưa chạy.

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
