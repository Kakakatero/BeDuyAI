# PHỤ LỤC BÁO CÁO KỸ THUẬT MẠNG (M1 – M6)

**Đồ án:** BeDuyAI (OpenGuard Kids)  
**Tài liệu này đáp ứng 6 hạng mục bắt buộc tại mục 6 của đề bài (`DoAn01.pdf`).**

---

## M1. Sơ đồ luồng gói tin (Packet Flow)

### 1.1. Đường đi của gói tin khi trẻ mở một trang

![Hình M1.1. Đường đi của truy vấn DNS khi trang bị chặn và khi được phép](hinh/m1_so_do_goi_tin.png)

*Hình M1.1. Đường đi của truy vấn DNS khi trang bị chặn và khi được phép*

1. **Trình duyệt:** trẻ nhập `instagram.com`. Trình duyệt xem bộ nhớ đệm của nó, không có thì nhờ hệ điều hành tìm địa chỉ IP.
2. **Stub resolver của Windows:** xem tệp `hosts` và bộ nhớ DNS. Không có thì gửi truy vấn DNS qua UDP tới máy chủ DNS ghi trên card mạng. Máy đã cài agent thì địa chỉ này là `127.0.0.1` hoặc `::1` (IPv6), tức là gói tin không rời khỏi máy.
3. **DNS proxy của agent (`agent/dns_proxy.py`):** nghe ở cổng 53, đọc tên miền trong gói tin rồi tra danh sách chặn, gồm 6 nhóm trong `blocked_domains.json` và các miền cha mẹ thêm. Tên miền con cũng bị chặn theo miền gốc.
4. **Trang bị chặn:** proxy không hỏi ra ngoài mà trả lời ngay NXDOMAIN (mã 3, tên miền không tồn tại). Trình duyệt không có địa chỉ IP nên không mở được kết nối nào tới trang đó. Agent ghi sự kiện `blocked_domain` vào hàng đợi để gửi lên máy chủ.
5. **Trang được phép:** proxy hỏi tiếp `8.8.8.8` ở cổng 53, nhận địa chỉ IP (mã 0) rồi trả về. Sau đó trình duyệt mới mở kết nối TCP và TLS tới trang web.

### 1.2. Minh họa bằng Wireshark

Nhóm bắt gói trên card loopback của máy Windows 10 lúc 11:41 ngày 28/12, trong lúc mở `instagram.com` bằng Chrome.

![Hình M1.2. Truy vấn và phản hồi DNS của instagram.com trên Wireshark](hinh/m1_wireshark.png)

*Hình M1.2. Truy vấn và phản hồi DNS của instagram.com trên Wireshark*

- Gói 628 đến 630 là ba truy vấn cho cùng một tên miền: bản ghi HTTPS, AAAA (IPv6) và A (IPv4). Địa chỉ gửi và nhận đều là `::1`.
- Gói 633 trả lời gói 630, cùng mã giao dịch `0x9e4a`. Cờ là `0x8183`, `Reply code: No such name (3)`, `Answer RRs: 0`: proxy không đưa địa chỉ nào.
- Từ gói 630 tới gói 633 mất khoảng 6,5 ms.

![Hình M1.3. Chrome báo DNS_PROBE_FINISHED_NXDOMAIN](hinh/m1_trang_loi.png)

*Hình M1.3. Chrome báo DNS_PROBE_FINISHED_NXDOMAIN*

---

## M2. So sánh các phương án chặn website

Nhóm chỉ đo DNS proxy, số liệu nằm ở M4. Các phương án còn lại được so sánh theo cách hoạt động, chưa có số đo hiệu năng đối chứng. Bản phân tích của Trí nằm ở [M2 chi tiết](measurements/M2_so_sanh_cach_chan.md).

| Tiêu chí | Tệp `hosts` | **DNS Proxy cục bộ (Chọn)** | Proxy HTTP(S) cục bộ | Bộ lọc WFP (Windows Filtering Platform) |
|---|---|---|---|---|
| **Độ chính xác** | Thấp (không hỗ trợ wildcard `*.domain.com`, phải liệt kê từng subdomain). | **Cao** theo tên miền & toàn bộ tên miền con (tra cứu hậu tố). | Rất cao (lọc được cả đường dẫn URL chi tiết). | Cao theo IP/Port, khó lọc theo tên miền thuần túy nếu không phân giải/inspect SNI. |
| **Khả năng chặn HTTPS** | Chặn ở tầng phân giải tên miền (trước khi mở TLS), không cần giải mã HTTPS. | **Tốt** (chặn trước khi kết nối TLS), không cần cài chứng chỉ MITM. | Có thể chặn cả miền theo đích `CONNECT`; muốn lọc đường dẫn trong HTTPS phải giải mã TLS và cài CA, có thể gặp certificate pinning. | Chặn được ở tầng kernel, nhưng cần phân tích TLS ClientHello (SNI) nếu lọc theo tên miền. |
| **Chi phí xây dựng** | Rất thấp (sửa file text). | **Trung bình** (lập trình UDP socket xử lý gói DNS chuẩn RFC 1035). | Cao (xử lý HTTP CONNECT, TLS termination, chứng chỉ). | Rất cao (viết driver/C++ Win32 API phức tạp). |
| **Khả năng bị vượt** | Dễ bị vượt nếu người dùng đổi DNS/dùng DoH hoặc dùng trình duyệt cache. | Có thể bị vượt nếu đổi DNS thủ công hoặc bật DoH (cần chặn DoH/khóa DNS). | Khó vượt hơn nếu ép proxy hệ thống, nhưng app ngoài không theo proxy vẫn lọt. | Khó vượt nhất (chặn ở tầng mạng/kernel). |
| **Ảnh hưởng hiệu năng** | Không đáng kể. | **Rất thấp** (chỉ xử lý gói DNS nhỏ vài trăm byte, không đi qua luồng video/tải file). | Cao (toàn bộ lưu lượng HTTP/HTTPS đi qua proxy). | Thấp nếu tối ưu tốt trong kernel. |

**Lý do chọn DNS Proxy cục bộ làm phương án chính:** Cân bằng tốt nhất giữa độ chính xác (hỗ trợ chặn toàn bộ tên miền con), không cần can thiệp giải mã HTTPS (giữ nguyên tính riêng tư và không gây lỗi chứng chỉ trình duyệt), chi phí xây dựng phù hợp bằng Python (`socket` UDP) và độ trễ cực thấp trên lưu lượng thực tế.

---

## M3. Phân tích đường vòng (Bypass Techniques)

Nhóm dùng bằng chứng ngày 05/12 và số đo đổi giờ, mô phỏng Tray UI ngày 28/12. Đợt 05/12 chạy agent console, DNS ở cổng thử và AppMonitor trong tài khoản hiện tại không nâng quyền. Ngày 28/12 nhóm cài thêm bản service trên một máy Windows 10. Ngày 29/12 nhóm tạo trên máy đó tài khoản thường `be-an` cho trẻ rồi chạy `agent/thu_tai_khoan_tre.ps1` để thử mười cách phá; Windows từ chối cả mười (Hình M3.1). Các mục chưa thử được ghi rõ, không tính là vượt được hoặc đã ngăn được.

| # | Kỹ thuật vượt rào | Cách thử | Kết quả thực tế và giới hạn | Biện pháp hiện có hoặc việc còn cần làm |
|---|---|---|---|---|
| 1 | Đổi DNS thủ công | Ngày 05/12 kiểm quyền ghi registry TCP/IP. Ngày 29/12 chạy `netsh` đổi DNS bằng tài khoản trẻ | Cả hai lần đều bị từ chối; `netsh` báo `The requested operation requires elevation` | Cho trẻ dùng tài khoản thường; chưa có bộ lọc chặn DNS đi thẳng ra ngoài |
| 2 | DoH | Ngày 05/12 gọi API DoH Cloudflare. Ngày 29/12 bật DNS bảo mật của Cloudflare trong Chrome rồi mở Instagram | Ngày 05/12 đi vòng được: agent không thấy truy vấn. Ngày 29/12, sau khi thêm danh sách chặn: agent chặn `chrome.cloudflare-dns.com`, Instagram không mở được (Hình M3.2) | Chặn 46 miền DoH, proxy, VPN theo tên. Máy chủ DoH gọi thẳng bằng IP hoặc nằm ngoài danh sách vẫn đi vòng được |
| 3 | Truy cập bằng IP | HTTP/HTTPS trực tiếp tới IP Facebook | HTTP trả 301; HTTPS bị từ chối vì chứng chỉ không khớp IP. Chưa xác nhận mở được trang | DNS proxy không xử lý kết nối bỏ qua DNS; chưa có lọc IP |
| 4 | Proxy/VPN | HTTP CONNECT qua proxy thử nghiệm ở loopback | Nhận HTTP 200, 367565 byte qua TLS hợp lệ; agent không thấy DNS Facebook. Chưa thử VPN hay tiện ích thật | Danh sách chặn một số miền proxy/VPN; proxy tự phân giải miền vẫn là giới hạn |
| 5 | Safe Mode | Cần khởi động vào Safe Mode with Networking | Chưa thử khởi động vào Safe Mode | Có hướng dẫn SafeBoot trong README, chưa xác nhận sau khi khởi động lại |
| 6 | USB boot | Cần khởi động hệ điều hành khác từ USB | Chưa thử | Cần cấu hình BIOS/UEFI bởi người quản trị; ngoài phần agent |
| 7 | Tài khoản Windows khác | Ngày 29/12 đăng nhập tài khoản thường `be-an` | Service vẫn chạy, `instagram.com` vẫn bị chặn, biểu tượng khay hiện trong tài khoản này | Một service dùng chung cho cả máy |
| 8 | Tắt Tray UI/agent | Ngày 28/12 Administrator tắt ngang service. Ngày 29/12 tài khoản trẻ thử dừng, xóa service, tắt tiến trình và tắt Tray UI | Windows bật lại service sau 5,7 giây. Tài khoản trẻ không dừng, xóa hay tắt được service; tắt được Tray UI nhưng service mở lại sau 16 giây | Service Recovery và tự mở lại Tray UI. Mỗi phép thử một lần |
| 9 | Đổi tên `.exe` | Chép PING.EXE thành `hoc_bai_m3.exe`, giữ SHA-256 trong luật | AppMonitor đóng tiến trình thật với `matched_by=sha256`, `renamed=true`; lần quét đầu 6,37 giây. Ngày 28/12 thử `game.exe` trên Windows 10: đóng sau 1,0 đến 1,4 giây | Đã nhận bằng SHA-256; sửa cả nội dung tệp thì không nhận ra |
| 10 | Sửa `hosts` | Ngày 05/12 thêm tên `.test` rồi hoàn nguyên. Ngày 29/12 mở tệp để ghi bằng tài khoản trẻ | Ngày 05/12 sửa được, vì máy thử đó cho Users toàn quyền với tệp này. Ngày 29/12, trên Windows 10 giữ quyền mặc định: bị từ chối | Kiểm quyền tệp `hosts` khi cài lên máy mới |
| 11 | Đổi giờ Windows | M6 ngày 28/12, có máy chủ giả gửi giờ thật | Lùi 3 giờ: 20 → 72 giây; về hôm qua: 72 → 84; tiến sang ngày mai: 85 → 99. Hạn mức giữ 60 phút | Đã đối chiếu giờ máy chủ. Ngày 29/12 tài khoản trẻ không đổi được giờ Windows. Khởi động khi chưa có mạng vẫn còn giới hạn |
| 12 | Sửa file agent | Ngày 05/12 mở `blocked_domains.json` để ghi ở thư mục thử trên ổ D:. Ngày 29/12 thử bằng tài khoản trẻ trên bản cài trong Program Files | Ngày 05/12 mở ghi được. Ngày 29/12 bị từ chối khi sửa `agent_service.py`, sửa `blocked_domains.json`, tạo tệp mới và đọc `agent_cache.db` | Cài vào `C:\Program Files` |
| 13 | Giả Tray UI | Mô phỏng Tray gửi trạng thái rảnh tay ngày 28/12 | Tray thật đếm thêm 6 giây; Tray giả đếm thêm 0. Ở trạng thái `locked`, số lệnh khóa/mở Tray là 0 khi Tray giả báo, là 2 khi không ai báo | Chưa vá; cần giảm phụ thuộc vào dữ liệu do Tray UI gửi. Chưa thử service SYSTEM |
| 14 | DoT | DNS qua TLS tới cổng TCP 853 | Chưa thử, chưa có số đo | DNS proxy không xử lý luồng DoT; chưa triển khai quy tắc tường lửa chặn cổng này |

![Hình M3.1. Tài khoản thường của trẻ thử phá agent, ngày 29/12](hinh/m3_tai_khoan_tre.png)

*Hình M3.1. Tài khoản thường của trẻ thử phá agent, ngày 29/12*

![Hình M3.2. Chrome không mở được Instagram khi bật DNS bảo mật](hinh/m3_doh.png)

*Hình M3.2. Chrome không mở được Instagram khi bật DNS bảo mật*

Nguồn và cách tái hiện: [M3 chi tiết](measurements/M3_vuot_chan.md), [kết quả mạng/AppMonitor](measurements/m3/20261205-164659/results.json), [kết quả quyền cục bộ và Tray thật](measurements/m3/20261205-164659/local-results.json), [M6](measurements/m6_clock_20261228-105544.txt), [mô phỏng Tray giả](measurements/m3/20261228-tray-gia/ket-qua.txt). Số thứ tự 1 đến 12 giữ theo bảng M3 chi tiết. Bằng chứng ngày 05/12 phản ánh phiên bản lúc đó; kết quả ngày 29/12 là của bản cài hiện tại.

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

**Đo lại lệnh khẩn qua Wi-Fi (28/12).** Máy chủ chạy trên máy Mac, agent chạy trên máy Windows 10, nối qua HTTPS và WSS. Script `scripts/do_do_tre.py` gửi 30 lệnh `add_time` cách nhau 3 giây. Độ trễ tính từ lúc máy chủ ghi lệnh tới lúc agent báo `applied`, cả hai mốc theo đồng hồ máy chủ nên không bị lệch giờ giữa hai máy.

| Thao tác | Thành công | p50 (ms) | p95 (ms) | Min (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|
| Cộng giờ `add_time` qua Wi-Fi | 30/30 | 134.6 | 286.2 | 29.6 | 2311.8 |

Mẫu chậm nhất mất 2,3 giây, chưa rõ nguyên nhân, vẫn dưới mức 5 giây. Số này nhỏ hơn bảng trên vì mốc kết thúc khác: bảng trên chờ trạng thái máy đổi, mà agent mỗi giây mới cập nhật trạng thái một lần.

**Đo quy tắc mới qua Wi-Fi (29/12).** Script `scripts/do_do_tre_quy_tac.py` đổi hạn mức cuối tuần 30 lần, chờ ngẫu nhiên 5 đến 60 giây trước mỗi lần. Độ trễ tính từ lúc lưu quy tắc tới lúc agent báo đã áp phiên bản mới, theo đồng hồ máy chủ.

| Thao tác | Thành công | p50 (giây) | p95 (giây) | Min (giây) | Max (giây) |
|---|---:|---:|---:|---:|---:|
| Đổi quy tắc qua Wi-Fi | 30/30 | 33.01 | 50.30 | 2.89 | 52.80 |

Cả 30 mẫu dưới 60 giây. Độ trễ trải đều vì agent hỏi quy tắc theo nhịp 60 giây, nên phụ thuộc lúc bố mẹ bấm lưu rơi vào đâu trong nhịp.

**Màn hình khóa thật (29/12).** Mốc cuối là lúc tiến trình `LogonUI` của màn hình khóa xuất hiện trên máy Windows. Độ lệch của hai đồng hồ so với máy chủ giờ NTP đã được trừ ra. Mỗi phép đo một lần.

| Tình huống | Kết quả |
|---|---|
| Bố mẹ bấm khóa trên web | Khóa sau khoảng 2,7 giây |
| Hết ô lịch lúc 10:00:00 | Khóa sau khoảng 3,4 giây |
| Hết hạn mức ngày | Nhắc khi còn 599, 299 và 59 giây; khóa khoảng 61 giây sau khi hết giờ (Hình M4.1) |

![Hình M4.1. Thông báo hết giờ và 60 giây lưu bài trên máy trẻ](hinh/m4_het_gio.png)

*Hình M4.1. Thông báo hết giờ và 60 giây lưu bài trên máy trẻ*

**Xóa dữ liệu trên hai máy (29/12).** Trước khi xóa, máy chủ và máy trẻ đều có 762 sự kiện, máy trẻ có thêm 5579 dòng DNS. Sau khi xóa từ web, máy chủ còn 0; máy trẻ còn 0 dòng DNS và 11 sự kiện mới, cùng ghi lúc 10:27:45.

Nguồn: [TXT M4/M5](measurements/m4m5_server_20261204-192907.txt), [CSV từng mẫu](measurements/m4m5_server_20261204-192907.csv), [CSV qua Wi-Fi](measurements/m4_lenh_khan_wifi_20261228.csv), [CSV quy tắc qua Wi-Fi](measurements/m4_quy_tac_wifi_20261229.csv), [ghi chép đo hai máy](measurements/M4_M5_hai_may.md).

---

## M5. Khả năng chịu lỗi (Fault Tolerance)

Nhóm thử ba kịch bản ngày 28/12 trên hai máy: máy chủ trên Mac, agent trên Windows 10, nối qua Wi-Fi bằng HTTPS và WSS. Giờ lấy từ nhật ký của agent, thời điểm tắt và bật do lệnh trên từng máy in ra.

| Kịch bản | Hành vi mong đợi | Hành vi thực tế | Thời gian phục hồi |
|---|---|---|---|
| 1. Mất mạng | Giữ quy tắc đã lưu, vẫn chặn và đếm giờ, xếp hàng sự kiện rồi gửi bù | Tắt Wi-Fi máy con hai lần. Agent báo mất máy chủ, vẫn chặn `instagram.com`. Có mạng lại thì tự nối và gửi bù 14 rồi 3 sự kiện | Khoảng 8 giây ở lần đầu (từ lúc thông mạng tới máy chủ), 17 giây ở lần hai (từ lúc bật Wi-Fi) |
| 2. Máy chủ ngừng | Như trên, agent tự nối lại khi máy chủ chạy | Tắt máy chủ 2 phút. Agent vẫn chặn tới lúc nối lại, sau đó gửi bù 11 sự kiện | Khoảng 47 giây từ lúc bật máy chủ |
| 3. Agent bị kết thúc | Service tự chạy lại, bộ đếm tiếp tục từ số cũ | Bản console: trong lúc agent tắt, máy không phân giải được tên miền nào. Bật lại bằng tay, bộ đếm đi từ 2466 lên 2515, không về 0. Bản service: Windows tự bật lại | 5,7 giây với bản service, sau đó agent nối máy chủ trong chưa tới 1 giây |

Con bấm xin thêm giờ lúc 11:47 (đang mất mạng) và 12:03 (máy chủ đang tắt). Cả hai yêu cầu lên web sau khi nối lại, mỗi yêu cầu đúng một lần (Hình M5.2).

![Hình M5.1. Nhật ký agent trong ba sự cố](hinh/m5_agent_log.png)

*Hình M5.1. Nhật ký agent trong ba sự cố*

![Hình M5.2. Các yêu cầu gửi lúc mất kết nối hiện trên web](hinh/m5_yeu_cau.png)

*Hình M5.2. Các yêu cầu gửi lúc mất kết nối hiện trên web*

![Hình M5.3. Số giây đã dùng máy chủ nhận được trước và sau khi agent bị tắt](hinh/m5_used_sec.png)

*Hình M5.3. Số giây đã dùng máy chủ nhận được trước và sau khi agent bị tắt*

**Nhận xét**

- DNS của card mạng trỏ về agent, nên khi agent tắt thì máy mất phân giải tên miền chứ không mở được trang bị chặn. Đây là hướng fail-closed.
- Bộ đếm được lưu mỗi 30 giây, nên tắt ngang có thể mất tối đa 30 giây. Ở lần thử này ước tính hụt khoảng 4 giây.
- Agent hỏi máy chủ theo chu kỳ nên thời gian nối lại phụ thuộc lúc máy chủ sống lại rơi vào đâu trong chu kỳ.
- Mỗi kịch bản mới thử một hoặc hai lần, chưa đủ để tính phân vị.

Ngày 04/12 Trí đo trên cùng một máy: máy chủ tắt 20 giây, WebSocket nối lại sau 19,11 giây và sự kiện nằm chờ lên máy chủ sau 37,19 giây. Agent bị tắt rồi được script bật lại thì nhận lệnh khóa đang chờ sau 3,25 giây.

Nguồn: [ghi chép đo hai máy](measurements/M4_M5_hai_may.md), [nhật ký agent](measurements/m5/log_agent_mat_mang_20261228.txt), [TXT ngày 04/12](measurements/m4m5_server_20261204-192907.txt).

---

## M6. Đồng bộ thời gian & Chống chỉnh đồng hồ

* **Cơ chế chống lùi đồng hồ hệ thống:**
  * Bộ đếm thời gian sử dụng (`quota_manager.py`) dựa trên **đồng hồ đơn điệu (*monotonic clock*, `time.monotonic()`)** của hệ điều hành thay vì `time.time()` (wall-clock), nên việc trẻ chỉnh lùi giờ hệ thống Windows không làm tăng ngược lại thời gian đã dùng.
  * Mỗi 60 giây, Agent đọc giờ máy chủ ở header `Date` của HTTP response khi gọi `GET /agent/policy`. Ngày, thứ và ô lịch 7×48 tính từ mốc này cộng với thời gian monotonic đã trôi qua, theo UTC+7. Giờ Windows chỉ dùng khi Agent vừa khởi động và chưa nối được máy chủ.
  * **Ngưỡng cảnh báo:** giờ Windows lệch giờ máy chủ quá 5 phút thì Agent ghi cảnh báo vào log và báo cho trẻ trên Tray UI.

* **Kết quả đo ngày 28/12** (`measure_clock.py`, Agent thật, đổi giờ Windows bằng `Set-Date`, máy chủ giả gửi giờ thật):

| Thay đổi giờ Windows | Bộ đếm (giây) | Hạn mức | Kết luận |
|---|---|---|---|
| Lùi 3 giờ, dùng 50 giây | 20 → 72 | 60 phút | Vẫn đếm tiếp; Agent cảnh báo lệch -10800 giây |
| Lùi về hôm qua (Chủ nhật), dùng 10 giây | 72 → 84 | 60 phút | Không về 0, không được hạn mức cuối tuần |
| Tiến sang ngày mai (khoảng 3 giây, sau đó Windows tự chỉnh lại) | 85 → 99 | 60 phút | Không về 0, không được hạn mức mới |

* **Hạn chế:** khởi động máy khi không có mạng thì Agent phải tin giờ Windows. Header `Date` không có chữ ký HMAC, nên cần HTTPS để máy khác trong LAN không sửa được. Chi tiết: `docs/measurements/M6_dong_ho.md`.
