# BeDuyAI Agent (Windows)

Phần chạy trên máy của trẻ. Người phụ trách: **Trí**. Server FastAPI: Trình. Dashboard: Duy.

```
Trình duyệt ──DNS/UDP 53──► dns_proxy (127.0.0.1:53, [::1]:53) ──► 8.8.8.8:53
                                   │ chặn → NXDOMAIN
agent_service.py (SYSTEM) ──HTTP GET /agent/policy + POST /agent/events mỗi 60s──► Server FastAPI
        │                 ◄══ WebSocket /ws/agent (luôn mở, server đẩy lệnh khẩn) ══
        ▲  HTTP 127.0.0.1:47800 /status (token cục bộ)
tray_ui.py (quyền user của trẻ) ─ biểu tượng khay + popup HTML/CSS
```

| File | Việc | Mạng |
|---|---|---|
| `agent_service.py` | Windows Service: heartbeat, áp policy, đếm giờ, quét app, API nội bộ cho Tray | HTTP(S)/TCP, loopback |
| `dns_proxy.py` | Chặn miền (cả miền con), SafeSearch bằng CNAME, ghi log mọi truy vấn, chuyển tiếp miền hợp lệ | DNS/UDP 53 |
| `app_monitor.py` | Liệt kê tiến trình (psutil), SHA-256 file exe, đóng app bị chặn | không |
| `quota_manager.py` | Đếm giờ bằng `time.monotonic()`, ngày và lịch 7×48 theo giờ server (`ServerClock`), nhắc 10/5/1 phút, ân hạn 60 giây | không |
| `group_budget.py` | Ngân sách giờ theo nhóm ứng dụng (học tập, trò chơi, giải trí), mỗi nhóm một bộ đếm riêng | không |
| `go_cai_dat.py` | Gỡ cài đặt bằng mật khẩu phụ huynh (mục 5) | HTTP(S) |
| `thu_tai_khoan_tre.ps1` | Thử các cách phá agent bằng tài khoản thường của trẻ | không |
| `local_cache.py` | SQLite: policy đã lưu, hàng đợi event (event_id không trùng), log DNS; tự xóa sau 90 ngày | không |
| `offline_handler.py` | Gọi server, biết đang online/offline, gửi bù event theo lô 100 (chống trùng bằng `event_id`) | HTTP(S)/TCP |
| `websocket_client.py` | Nhận lệnh khẩn (khóa ngay, cộng giờ), trả lời processing/applied/failed, tự kết nối lại | WebSocket/TCP |
| `tray_ui.py` + `templates/` | Biểu tượng khay, thông báo, popup HTML + CSS thuần | HTTP tới 127.0.0.1 |
| `blocked_domains.json` | 6 danh sách chặn, 232 miền; danh sách `education` 35 miền học tập; `groups` xếp chúng vào 6 nhóm phân loại của đề; nhóm người lớn là 39 miền mô phỏng `.example` (mục 5) | |
| `config.json` | Cấu hình (giải thích ở dưới) | |

## 1. Cài đặt

Cần Windows 10/11 và Python 3.11 trở lên. Khi cài Python, chọn **Install for all users** để service (chạy dưới SYSTEM) dùng được.

```bash
cd agent
pip install -r requirements.txt
```

## 2. Cấu hình

`config.json`:

| Khóa | Ý nghĩa |
|---|---|
| `server_url` | Địa chỉ server của Trình. Cùng máy: `http://127.0.0.1:8000`. Máy khác trong LAN: dùng IP LAN của máy server, vd `https://192.168.1.10:8443` |
| `server_ca_file` | File chứng chỉ CA tự ký của nhóm (`ca.crt`, Trình gửi; file công khai, không phải khóa bí mật). Đường dẫn tương đối tính từ thư mục agent. Có giá trị thì agent **chỉ** tin chứng chỉ do CA này cấp (pinning) |
| `device_id` | Tên máy này, gửi lên server lúc ghép đôi (mỗi máy 1 tên, trùng thì server trả 409) |
| `heartbeat_interval` | Số giây giữa 2 lần GET /agent/policy (đề yêu cầu policy có hiệu lực ≤ 60 giây) |
| `dns_upstream` | DNS thật để chuyển tiếp miền hợp lệ |
| `dns_port` | Cổng DNS proxy, mặc định 53 |
| `local_api_port` | Cổng API nội bộ giữa Service và Tray UI (chỉ nghe 127.0.0.1) |
| `data_dir` | Nơi lưu `local_token` (Tray UI đọc) và thư mục `private\` chứa `agent_cache.db`, `agent.log`. Bản cũ có `agent_cache.db` để ngoài thì agent tự chuyển vào `private\`, giữ token đã ghép đôi |
| `default_policy` | Policy dùng khi chưa từng nhận policy từ server (mặc định 6-11 tuổi: chặn cả 6 nhóm, 120 phút mỗi ngày). Phải giống mặc định trong `load_policy` của `server/main.py`; `tests/test_agent_voi_server.py` kiểm tra hai bên trùng nhau |

Thông tin bí mật **không** ghi vào file code, mà đặt bằng biến môi trường:

| Biến | Ý nghĩa |
|---|---|
| `BEDUYAI_POLICY_KEY` | Khóa bí mật dùng chung với server để kiểm tra chữ ký HMAC của policy. Không có thì agent từ chối mọi policy mới |
| `BEDUYAI_DATA_DIR` | (Tùy chọn) đổi thư mục dữ liệu, tiện khi thử nghiệm |

Token thiết bị **không** đặt bằng tay: agent tự lấy khi ghép đôi và lưu trong bảng `kv` của `agent_cache.db`.

## 3. Chạy thử (chế độ console, không cần cài service)

Ghép đôi (1 lần): bố mẹ đăng nhập web, tạo mã ghép đôi 8 ký tự (sống 10 phút), rồi trên máy trẻ:

```bash
set BEDUYAI_POLICY_KEY=khoa-bi-mat-chung-voi-server
python agent_service.py pair K7M2QX4P
```

Cửa sổ 1 — agent:

```bash
set BEDUYAI_POLICY_KEY=khoa-bi-mat-chung-voi-server
python agent_service.py console
```

Cửa sổ 2 — Tray UI:

```bash
python tray_ui.py
```

Cửa sổ 3 — thử DNS proxy:

```bash
nslookup facebook.com 127.0.0.1
```

Kết quả mong đợi: `Non-existent domain` (bị chặn). Còn `nslookup wikipedia.org 127.0.0.1` trả về địa chỉ IP.
Muốn thử riêng DNS proxy mà không cần server: `python dns_proxy.py`.

Thử SafeSearch:

```bash
nslookup www.google.com 127.0.0.1
```

Kết quả mong đợi: `Name: forcesafesearch.google.com`, `Aliases: www.google.com` (CNAME sang bản an toàn).
`mail.google.com` thì không bị đổi. YouTube chỉ bị ép chế độ hạn chế khi nhóm `streaming` **không** bị chặn (nếu bị chặn thì NXDOMAIN luôn).

Xem log truy vấn DNS (cần cài `sqlite3`, hoặc mở file bằng DB Browser for SQLite):

```bash
sqlite3 C:\ProgramData\BeDuyAI\private\agent_cache.db "SELECT * FROM dns_log ORDER BY ts DESC LIMIT 20"
```

Thử chặn app đã đổi tên (câu hỏi vấn đáp "đổi notepad.exe thành game.exe"):

1. Lấy SHA-256 của file: `certutil -hashfile C:\Windows\System32\PING.EXE SHA256`.
2. Cho vào policy: `"blocked_apps": [{"name": "pinggame.exe", "sha256": "<mã vừa lấy>", "label": "Ping Game"}]`.
3. Chép `PING.EXE` ra Desktop, đổi tên thành `game.exe`, chạy `game.exe -n 60 127.0.0.1`.
4. Trong ~2 giây tiến trình bị đóng, Tray UI báo "đã đổi tên thành game.exe nhưng vẫn nhận ra nhờ mã SHA-256".
   `ping.exe` gốc trong `C:\Windows` vẫn chạy bình thường (agent không đụng tới thư mục Windows).

Kiểm thử tự động (không cần server, không cần quyền admin, cần `pip install pytest websockets`):

```bash
cd agent
python -m pytest -v
```

- `test_rules.py` (28 test): lịch 7×48, đếm giờ (nhắc 10/5/1 phút, ân hạn đủ 60 giây kể cả khi nhịp không đều hoặc được cộng giờ giữa chừng, idle, máy ngủ, lùi đồng hồ, lùi về cuối tuần, khởi động lại, bố mẹ khóa/cộng giờ), chặn miền con, rút gọn tên miền cấp hai, chữ ký HMAC, nhận app đổi tên bằng SHA-256, app mở/tắt.
- `test_server_clock.py` (6 test): quota theo ngày của server khi giờ Windows nhanh/chậm 1 ngày, không theo múi giờ Windows, cảnh báo 1 lần khi lệch quá 5 phút, bỏ qua header `Date` sai dạng.
- `test_offline_handler.py` (4 test): gửi sự kiện theo lô, 1 sự kiện sai (422) không làm kẹt hàng đợi, mất mạng vẫn giữ hàng đợi.
- `test_tls.py` (6 test): chỉ tin CA của nhóm; từ chối chứng chỉ do CA lạ ký, sai IP, hết hạn; server giả không nhận được mã ghép đôi hay token.
- `test_private_data.py` (4 test): bản cũ chuyển `agent_cache.db` vào `private\` mà không mất token; `wipe_data` xóa cả `agent.log` và log các ngày trước; Tray UI tắt thì không ghi trang web / app trẻ dùng nhưng vẫn chặn và báo `blocked_app`.
- `test_wipe_data.py` (4 test): lệnh `wipe_data` xóa cả sự kiện chưa gửi và log DNS, giữ policy/token/bộ đếm; mở thẳng file SQLite không đọc lại được tên miền đã xóa; server gửi lại lệnh cũ thì không xóa nhầm sự kiện mới.
- `test_wipe_race.py` (13 test): `wipe_data` xóa cả dữ liệu trong RAM; truy vấn DNS, lần quét app, lô sự kiện đang xử lý dở lúc xóa không quay lại; hoạt động sau lúc xóa vẫn được ghi.
- `test_command_startup.py` (15 test): lệnh khóa, cộng giờ tới lúc agent vừa khởi động, khởi động lại hoặc vừa sang ngày mới; server gửi lại lệnh thì không cộng 2 lần; lệnh báo thất bại thì bộ đếm giữ nguyên.
- `test_policy_sync.py` (12 test): theo mặc định của server ở phiên bản 0, máy còn giữ mặc định cũ, ghép đôi lại với gia đình khác, policy cũ hoặc sai chữ ký bị từ chối, khởi động lại lúc mất mạng.
- `test_tray_guard.py` (6 test): Tray UI bị tắt lúc máy đang khóa thì service khóa Windows và mở lại Tray UI; không lặp mỗi giây; chạy `console` hoặc không ai đăng nhập thì không làm gì.
- `test_bypass.py` (16 test): tên miền DoH, proxy, VPN luôn bị chặn dù bố mẹ không bật nhóm nào; không chặn nhầm `www.google.com`, `classroom.google.com`, `cloudflare.com`; bố mẹ mở riêng 1 miền được; danh sách này không phải nhóm thứ 7.
- `test_group_budget.py` (10 test): hai bộ đếm chạy độc lập, nhắc 5/1 phút, hết 45 phút thì chỉ đóng trò chơi, khởi động lại hay lùi ngày không được thêm giờ, đổi tên file vẫn đúng nhóm.
- `test_tray_popup.py` (3 test): popup đang mở thì số tự cập nhật, đang ẩn thì không nạp gì; ghi chú số phút đã bỏ phần giây.
- `test_go_cai_dat.py` (4 test): sai mật khẩu thì không đổi gì, trả DNS trước khi dừng service, bước nào lỗi thì chạy lại được.
- `test_heartbeat_usage.py` (2 test): heartbeat có số giây đã dùng và ngày sử dụng khi có bộ đếm; bỏ các trường này khi chưa có số liệu.
- `test_dns_ttl.py` (3 test): giới hạn TTL và xóa cache DNS khi nhận luật mới.

Ngày 28/12, sau đợt sửa 4 lỗi (lệnh mất lúc khởi động, `wipe_data` sót dữ liệu, mặc định lệch server, ân hạn hụt giây) chạy đủ 119 test đều qua. Trước đợt sửa bộ này có 71 test. Máy thử có thư mục `.pytest_cache` và thư mục tạm pytest cũ bị lỗi quyền, nên lần chạy dùng `-p no:cacheprovider --ignore=.pytest_cache` và `--basetemp` trỏ tới thư mục tạm mới. Không đổi ACL để chạy test. Lệnh và kết quả của lần chạy 71 test lưu trong [biên bản kiểm tra phần Trí](../docs/measurements/kiem-tra-tri-20261228.txt).

Agent thật nối với server thật của Trình (4 kịch bản, chỉ chạy trên Windows, cần cài cả `server/requirements.txt`; không mở cổng 53, không cài service, không khóa màn hình): `python -m pytest tests/test_agent_voi_server.py -v`, chạy từ thư mục gốc của repo.

Đo hiệu năng, độ chính xác và chịu lỗi (F1, F2, M4, M5, M6). Mỗi script ghi CSV thô + file `.txt` (điều kiện đo, bảng p50/p95) vào `docs/measurements/`; cách đo ghi ở đầu mỗi file:

| Script | Đo gì | Thời gian |
|---|---|---|
| `python measure_dns.py` | Độ trễ DNS hỏi thẳng 8.8.8.8 / qua proxy của agent / miền bị chặn (100 + 100 + 50 mẫu) | ~1 phút |
| `python measure_resources.py` | CPU, RAM của agent lúc rảnh và lúc có tải DNS (60 + 60 mẫu) | ~2 phút |
| `python measure_quota_accuracy.py [số phút]` | Sai số đếm giờ (F1: không quá ±30 giây/giờ): agent thật đếm, so với đồng hồ của script mỗi phút; script giữ máy không ngủ | 60 phút |
| `python measure_f2.py` | F2: chặn được bao nhiêu trong tập 50 miền (đề: ≥ 95%), có chặn nhầm miền nào trong 20 miền giáo dục không (đề: 0); hỏi qua proxy của agent và hỏi thẳng 8.8.8.8 để biết miền có tồn tại | ~1 phút |
| `python measure_clock.py` (PowerShell "Run as administrator") | M6: đổi giờ Windows lùi 3 giờ, về hôm qua, sang ngày mai trong lúc agent đếm giờ, có server giả gửi giờ thật; cuối cùng tự trả giờ máy về đúng | ~1,5 phút |
| `python measure_with_server.py <thư mục server>` | Chạy server của Trình + agent thật trên máy này: độ trễ `lock_now`, `add_time`, policy (30 mẫu mỗi loại), `wipe_data`; M5: tắt server 20 giây, tắt agent đột ngột | ~35 phút |

`measure_with_server.py` cần các gói của server (`pip install -r requirements.txt` trong thư mục server, có `websockets` cho WebSocket). Server chạy `http://127.0.0.1` nên số đo không gồm độ trễ mạng LAN và TLS.

Trẻ xin thêm giờ: chuột phải biểu tượng khay → **Xin thêm giờ**. Agent ghi sự kiện `unlock_request` (mỗi 5 phút tối đa 1 lần), heartbeat kế tiếp gửi lên, bố mẹ thấy ở trang Yêu cầu trên web.

## 4. Cho Windows dùng DNS proxy

Mặc định Windows hỏi DNS của router. Phải đổi DNS của card mạng sang proxy (cửa sổ **Administrator**, thay `Wi-Fi` bằng tên card, xem bằng `netsh interface show interface`):

```bash
netsh interface ipv4 set dnsservers name="Wi-Fi" source=static address=127.0.0.1 validate=no
```

```bash
netsh interface ipv6 set dnsservers name="Wi-Fi" source=static address=::1 validate=no
```

Phải đặt cả IPv6: nếu card mạng còn DNS IPv6 của router, Windows có thể hỏi qua đó và đi vòng proxy.
Sau khi đổi luật, xóa cache DNS của Windows để thấy kết quả ngay: `ipconfig /flushdns`.

Trả lại như cũ:

```bash
netsh interface ipv4 set dnsservers name="Wi-Fi" source=dhcp
```

```bash
netsh interface ipv6 set dnsservers name="Wi-Fi" source=dhcp
```

Bắt gói bằng Wireshark: gói giữa trình duyệt và proxy đi trên loopback, cần chọn card **Adapter for loopback traffic capture** (có khi cài Npcap). Gói proxy gửi tới 8.8.8.8 thì bắt trên card Wi-Fi/Ethernet, lọc `udp.port == 53`.

## 5. Cài thành Windows Service (cửa sổ Administrator)

Chép thư mục `agent` vào `C:\Program Files\BeDuyAI\agent` và cài gói vào Python bản "for all users" (không dùng `.venv` trong repo). Service chạy dưới SYSTEM, nên ai sửa được file `.py`, `config.json`, `blocked_domains.json` hay gói Python của nó là gỡ được luật chặn và chạy code với quyền cao nhất máy. `C:\Program Files` chỉ cho nhóm Users đọc. Gốc ổ phụ như `D:\` thì Windows mặc định cho Users quyền ghi `(RX,W)`, nên không chạy service từ repo trên ổ D:. Kiểm bằng `icacls "C:\Program Files\BeDuyAI\agent"`: các dòng `BUILTIN\Users` chỉ được có quyền đọc `(RX)` hoặc `(GR,GE)`, không có `W`, `M` hay `F`.

Các lệnh dưới đây chạy được trong cả Command Prompt và PowerShell. Trong PowerShell phải gõ `sc.exe`, vì `sc` ở đó là lệnh khác. Nếu máy đã cài gói cho riêng một tài khoản, `pip` sẽ báo "already satisfied" và service không thấy gói; khi đó đặt `$env:PYTHONNOUSERSITE="1"` trong PowerShell rồi chạy lại `python -m pip install -r requirements.txt`.

```bash
pywin32_postinstall -install
```

```bash
python agent_service.py install
```

Đặt biến môi trường riêng cho service (service không đọc biến `set` ở cửa sổ dòng lệnh):

```bash
reg add HKLM\SYSTEM\CurrentControlSet\Services\BeDuyAIAgent /v Environment /t REG_MULTI_SZ /d "BEDUYAI_POLICY_KEY=khoa-bi-mat" /f
```

Tự khởi động lại khi bị tắt (Service Recovery Options của SCM), và tự chạy khi bật máy:

```bash
sc.exe failure BeDuyAIAgent reset= 86400 actions= restart/5000/restart/5000/restart/5000
```

```bash
sc.exe config BeDuyAIAgent start= auto
```

Cho service chạy cả trong Safe Mode with Networking (M3 mục 5). Safe Mode chỉ bật những service có tên trong `SafeBoot`; không có khóa này thì trẻ vào Safe Mode là không bị đếm giờ, không bị đóng app:

```bash
reg add "HKLM\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\BeDuyAIAgent" /ve /t REG_SZ /d Service /f
```

```bash
python agent_service.py start
```

Nạp danh sách người lớn thật. Đề cấm nộp kèm tên miền người lớn, nên nhóm `adult` trong repo chỉ có `nguoi-lon01.example` … `nguoi-lon39.example`, và bản cài từ repo **chưa chặn trang người lớn thật nào**. Khi triển khai, người cài mở `C:\Program Files\BeDuyAI\agent\blocked_domains.json` bằng quyền Administrators, thay mảng `domains` của nhóm `adult` bằng danh sách thật (mỗi mục 1 tên miền viết thường, miền con tự bị chặn theo), rồi khởi động lại service vì agent chỉ đọc file lúc khởi động. Không commit file đã thay:

```bash
python agent_service.py restart
```

Chỉ SYSTEM và Administrators được ghi thư mục dữ liệu, tài khoản thường (trẻ) chỉ được đọc (SID dùng được trên mọi ngôn ngữ Windows):

```bash
icacls C:\ProgramData\BeDuyAI /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX"
```

Thư mục `private` (token thiết bị, `agent_cache.db`, `agent.log`): trẻ **không** được đọc. Đọc được token thì trẻ giả làm máy để gửi sự kiện giả, hoặc nối WebSocket thay agent rồi báo "đã khóa" mà không khóa. Chạy sau khi service đã chạy 1 lần (thư mục đã được tạo):

```bash
icacls C:\ProgramData\BeDuyAI\private /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
```

Sau bước này chạy `console` hay `pair` phải mở cửa sổ Administrator.

Tắt DNS bảo mật (DoH) trong trình duyệt (M3 mục 2). Nếu không tắt, trình duyệt gửi câu hỏi tên miền bên trong HTTPS tới máy chủ DoH, và DNS proxy không thấy câu hỏi đó. Agent đã chặn tên miền của các máy chủ DoH phổ biến (mục `bypass` trong `blocked_domains.json`), nhưng trẻ vẫn có thể nhập máy chủ DoH bằng địa chỉ IP (vd `https://1.1.1.1/dns-query`). Chính sách dưới đây tắt hẳn DoH, và trẻ không bật lại được vì mục cài đặt bị khóa với dòng "managed by your organization":

```bash
reg add "HKLM\SOFTWARE\Policies\Google\Chrome" /v DnsOverHttpsMode /t REG_SZ /d off /f
```

```bash
reg add "HKLM\SOFTWARE\Policies\Microsoft\Edge" /v DnsOverHttpsMode /t REG_SZ /d off /f
```

```bash
reg add "HKLM\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS" /v Enabled /t REG_DWORD /d 0 /f
```

```bash
reg add "HKLM\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS" /v Locked /t REG_DWORD /d 1 /f
```

Kiểm tra: mở `chrome://policy` hoặc `edge://policy` thấy `DnsOverHttpsMode = off`; Firefox mở `about:policies`. Khi gỡ agent thì xóa các khóa này: `reg delete "HKLM\SOFTWARE\Policies\Google\Chrome" /v DnsOverHttpsMode /f`, làm tương tự với Edge, và `reg delete "HKLM\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS" /f`.

**Gỡ cài đặt bằng mật khẩu phụ huynh.** Mở cửa sổ Administrator trên máy của con, lúc máy chủ đang chạy:

```bash
python "C:\Program Files\BeDuyAI\agent\go_cai_dat.py"
```

Máy chủ kiểm mật khẩu, thu hồi token và ghi nhật ký. Đúng mật khẩu thì script trả DNS về tự động, dừng và xóa service, xóa khóa Safe Mode và `C:\ProgramData\BeDuyAI`. Sai mật khẩu hoặc không nối được máy chủ thì không đổi gì; sai 5 lần thì phải đợi 15 phút. Sau đó xóa tay thư mục chương trình và các khóa chính sách trình duyệt ở trên. Người có quyền Administrators vẫn gỡ được bằng lệnh Windows mà không cần mật khẩu, nên tài khoản của trẻ không được có quyền này.

Tray UI: service tự mở `tray_ui.py` (bằng `pythonw.exe`) trong phiên của người đang ngồi trước máy, kể cả tài khoản bố mẹ, và mở lại nếu bị tắt, nên không cần shortcut Startup. Chạy `console` thì phải tự mở `python tray_ui.py`.
Tài khoản của trẻ **không** được thuộc nhóm Administrators.

Log: `C:\ProgramData\BeDuyAI\private\agent.log` (mỗi nửa đêm sang file mới, giữ 90 ngày; lệnh `wipe_data` xóa hết). Gỡ: `python agent_service.py stop` rồi `python agent_service.py remove`, xóa khóa Safe Mode: `reg delete "HKLM\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\BeDuyAIAgent" /f`.

## 6. Hợp đồng dữ liệu với server (đã ghép đôi ngày 22/11, đo loopback ngày 04/12)

Agent chỉ gọi các đường `/agent/...`, `/enroll`, `/token/refresh`. Đường `/policy`, `/events` (không có `/agent`) là của web bố mẹ, dùng cookie.

### Trả lời các câu Trình hỏi

1. **Khóa HMAC:** đúng, server và agent dùng chung 1 khóa trong biến môi trường `BEDUYAI_POLICY_KEY`. Trình tạo khóa (`secrets.token_hex(32)`), gửi riêng cho Trí, không đưa lên Git. Chạy service thì đặt khóa bằng `reg add` ở mục 5.
   Giới hạn: khóa nằm trên máy trẻ; ai đọc được khóa thì tự ký được policy giả. Sau này nên đổi sang chữ ký khóa công khai (Ed25519: server giữ khóa bí mật, agent chỉ có khóa công khai).
2. **`event_id`:** đồng ý không lưu thành trường thứ 8 của sự kiện. Nhưng `event_id` phải là mã của **từng sự kiện**, không phải của cả lô: lô gửi lại có thể khác lô cũ (đã thêm sự kiện mới) nên server phải nhận ra từng sự kiện đã lưu. Server hiện băm `device_id:event_id` thành `event_hash` là đúng ý này.
3. **Lưu token ở đâu:** bảng `kv` trong `private\agent_cache.db` (khóa `device_tokens`; thư mục `private` trẻ không đọc được), đúng như Trình đề xuất. Mỗi lần refresh agent lưu **cả hai** token mới.
4. **`child_id` = `null`:** chấp nhận tới khi server có tính năng gắn bé với thiết bị.
5. **Lệnh khẩn dưới 5 giây:** agent đã dùng WebSocket `/ws/agent` với server của Trình trong phép đo loopback ngày 04/12. M4 ghi thời gian tới lúc trạng thái agent đổi; còn cần đo màn hình khóa thật qua HTTPS/WSS và Wi-Fi.
6. **`policy_id`** = `policy_version` dạng chuỗi; `duration_sec` của app: `app_stop` mang tổng số giây của lần chạy đó.

### Luồng token

1. `python agent_service.py pair <mã>` gọi `POST /enroll {"code", "device_id"}` (không cần token) → lưu cặp `access_token` (15 phút) + `refresh_token` (30 ngày, dùng 1 lần).
2. Mọi request `/agent/...` gửi header `Authorization: Bearer <access_token>`.
3. Server trả **401** → agent gọi `POST /token/refresh {"refresh_token"}`, lưu cặp mới, gửi lại request đúng 1 lần.
4. `/token/refresh` cũng trả 401 (hết 30 ngày hoặc máy bị bố mẹ gỡ) → agent xóa token, ghi log "phải ghép đôi lại", vẫn chạy bằng policy đã lưu (fail-closed).

| Mã | Ở đâu | Agent làm gì |
|---|---|---|
| 400 | `/enroll` | báo "mã sai, hết hạn hoặc đã dùng" |
| 409 | `/enroll` | báo "`device_id` đã ghép đôi rồi" |
| 401 | `/agent/*` | refresh rồi thử lại 1 lần |
| 403 | `/agent/*` | lỗi cấu hình (`device_id` không khớp token): ghi log, sự kiện vẫn nằm trong hàng đợi |
| 422 | `/agent/events` | có sự kiện sai dạng: chia đôi lô gửi lại để tìm đúng sự kiện sai, đánh dấu nó "bị từ chối" (không gửi lại), các sự kiện khác vẫn lên server |
| mất mạng / 5xx | mọi nơi | giữ hàng đợi, thử lại ở heartbeat sau |

**Heartbeat** — `GET /agent/policy?device_id=win-01&applied_version=3`, header `Authorization: Bearer <access_token>`. Server trả:

```json
{
  "policy": {
    "policy_version": 4,
    "child_id": "an",
    "quota_minutes": {"weekday": 90, "weekend": 150},
    "schedule": null,
    "blocked_categories": ["social", "game", "adult", "gambling", "shopping", "streaming"],
    "extra_blocked_domains": ["example.org"],
    "allowed_domains": [],
    "safesearch": true,
    "blocked_apps": [{"name": "robloxplayerbeta.exe", "sha256": null, "label": "Roblox"}],
    "allowed_apps": [{"sha256": "<64 ký tự hex>", "label": "Máy tính bỏ túi"}]
  },
  "signature": "<hex>"
}
```

- `app_budgets`: vd `[{"group": "game", "minutes": 45, "apps": [{"name": "game.exe"}]}]`. `group` là `study`, `game` hoặc `fun`; `minutes` là `null` thì chỉ đếm, không giới hạn riêng. Đếm theo cửa sổ đang ở trước mặt trẻ, hết giờ thì chỉ đóng ứng dụng của nhóm đó. Thời gian của mọi nhóm vẫn tính vào tổng giờ trong ngày.
- `blocked_apps`: chặn nếu khớp **tên** hoặc **SHA-256** (một trong hai). `allowed_apps`: chỉ theo SHA-256 (cho phép theo tên thì đổi tên là lọt), ưu tiên hơn `blocked_apps`.
- `safesearch`: thiếu khóa này thì agent coi như `true`.

- `signature = HMAC-SHA256(BEDUYAI_POLICY_KEY, json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))`.
- Agent chỉ áp dụng khi `policy_version` **lớn hơn** bản đang có và chữ ký đúng. Có hai ngoại lệ, đều vẫn phải đúng chữ ký:
  - Phiên bản 0 (bố mẹ chưa lưu luật lần nào) là mặc định của server. Agent đang ở phiên bản 0 mà nội dung khác thì nhận theo server, để số phút trên máy trẻ khớp Dashboard.
  - Gói đầu tiên sau khi ghép đôi được nhận dù phiên bản thấp hơn: máy có thể còn giữ luật của gia đình cũ. Nhận xong thì lại so phiên bản như thường.
- `schedule`: `null` hoặc 7 chuỗi (Thứ 2 → Chủ nhật), mỗi chuỗi 48 ký tự `1`/`0` (ô 30 phút).
- `applied_version` cho server biết agent đang áp dụng bản nào (dùng để đo độ trễ policy).

**Gửi event** — `POST /agent/events`, header `Authorization: Bearer <access_token>`. Gửi sau mỗi heartbeat thành công, mỗi lô tối đa 100 event (cũ nhất trước). Mỗi event đúng 7 trường của đề + `event_id`:

```json
{"device_id": "win-01", "events": [
  {"event_id": "uuid4", "ts": "2026-11-13T07:00:00+00:00", "device_id": "win-01", "child_id": "an",
   "type": "blocked_domain", "subject": "facebook.com", "duration_sec": 0, "policy_id": "4"}
]}
```

- Server trả 200 + JSON (vd `{"received": 100, "stored": 98, "duplicate": 2}`). Agent chỉ đánh dấu "đã gửi" khi nhận 200.
- Server lưu cả lô hoặc không lưu gì, nên 1 sự kiện sai dạng làm cả lô bị 422. Nếu cứ gửi lại y nguyên thì hàng đợi kẹt mãi.
  Agent chia đôi lô và gửi từng nửa cho tới khi còn đúng sự kiện sai, ghi log kèm lý do server trả về,
  rồi đánh dấu nó `sent = 2` trong bảng `events` (giữ lại để xem, tự xóa sau 90 ngày). 1 sự kiện sai trong lô 100 tốn thêm khoảng 14 request, chỉ 1 lần.
- Server nhớ `event_id` theo từng thiết bị, gặp trùng thì bỏ qua (không báo lỗi): nếu câu trả lời bị mất trên đường về, agent gửi lại cả lô.
- Event do lệnh khẩn sinh ra: `locked` với subject `parent`; `override_granted` với subject `add_time`, `duration_sec` = số giây được cộng.

**Lệnh khẩn** — WebSocket `ws://<server>/ws/agent?device_id=win-01` (`wss://` nếu server dùng https), header `Authorization: Bearer <token>`.
FastAPI: `@app.websocket("/ws/agent")`. Phải cài `pip install "uvicorn[standard]"`: uvicorn trần không có thư viện WebSocket nên trả 404 cho mọi kết nối WebSocket.

Server gửi xuống, ký HMAC giống policy (`signature = HMAC-SHA256(BEDUYAI_POLICY_KEY, canonical JSON của command)`):

```json
{"command": {"command_id": "c-17", "type": "lock_now"}, "signature": "<hex>"}
{"command": {"command_id": "c-18", "type": "add_time", "minutes": 15}, "signature": "<hex>"}
{"command": {"command_id": "c-19", "type": "wipe_data"}, "signature": "<hex>"}
```

Mỗi lệnh agent trả lời 2 tin nhắn:

```json
{"command_id": "c-17", "status": "processing", "detail": ""}
{"command_id": "c-17", "status": "applied", "detail": "đã khóa máy"}
```

- `status`: `processing` (đang xử lý) rồi `applied` (đã áp dụng) hoặc `failed` (thất bại; `detail` ghi lý do: sai chữ ký, lệnh lạ, `minutes` ngoài 1-240).
- `command_id` phải duy nhất. Agent nhớ 5000 lệnh gần nhất: nhận lại lệnh cũ thì trả `applied` + "lệnh này đã áp dụng trước đó", không cộng giờ 2 lần. Mã lệnh và bộ đếm được ghi trong cùng một giao dịch SQLite, nên agent bị tắt ngang cũng không cộng 2 lần. Vì vậy server nên gửi lại các lệnh chưa nhận được `applied`/`failed` khi agent kết nối lại.
- Lệnh tính theo ngày của server. Agent đọc giờ server ở header `Date` lúc bắt tay WebSocket, trước khi nhận lệnh đầu tiên, nên lệnh tới lúc agent vừa khởi động vẫn giữ được.
- `lock_now`: khóa tới khi bố mẹ gửi `add_time` hoặc sang ngày mới. `add_time`: cộng giờ cho hôm nay và mở khóa nếu đang bị bố mẹ khóa; nếu đang ngoài khung giờ thì máy vẫn khóa (`detail` báo rõ).
- `wipe_data` (server gửi khi bố mẹ bấm "Xóa dữ liệu của con", `DELETE /events`): xóa hết sự kiện (kể cả chưa gửi, để dữ liệu cũ không quay lại server khi có mạng) và log DNS trong `agent_cache.db`, ghi đè bằng 0 (`PRAGMA secure_delete`). Xóa cả dữ liệu đang nằm trong RAM: truy vấn DNS chờ ghi hoặc đang chờ DNS thật trả lời, miền/app vừa bị chặn trên Tray UI, danh sách app đang chạy (app còn mở sẽ sinh lại `app_start` như lúc agent vừa khởi động). Lô sự kiện đang gửi dở thì agent đợi gửi xong (tối đa khoảng 10 giây mỗi request) rồi mới xóa và báo `applied`. Giữ policy, token, bộ đếm quota (xóa bộ đếm thì trẻ được dùng lại từ đầu ngày). Báo trẻ trên Tray UI; `detail` ghi số dòng đã xóa. Máy tắt lúc bấm thì server giữ lệnh, nối lại mới xóa.

## 7. Khi mất mạng (nhóm chọn fail-closed)

Khi mất liên lạc với máy chủ, agent giữ luật đã lưu. Các giới hạn của bản cài hiện tại ghi ở mục 8:

- Mất kết nối server: dùng policy đã lưu trong SQLite, vẫn chặn web/app, vẫn đếm giờ. Event xếp hàng, có mạng lại thì gửi bù ở heartbeat kế tiếp. WebSocket tự kết nối lại (thử sau 5, 10, 20... tối đa 60 giây).
- Chưa từng nhận policy: dùng `default_policy` (6-11 tuổi, chặn cả 6 nhóm).
- Agent bị tắt: nếu DNS của card vẫn trỏ về 127.0.0.1 thì các truy vấn mới tới proxy không có phản hồi; cache, DoH hoặc kết nối đang mở vẫn có thể đi vòng. Mục 5 cấu hình SCM thử khởi động lại sau 5 giây, lần thử ngày 28/12 mất 5,7 giây.
- Đổi lại: lúc mất mạng, lệnh khẩn của bố mẹ (cộng giờ) không tới được.

## 8. Giới hạn hiện tại (cập nhật 29/12)

- Tray UI giả: trẻ đọc được `local_token`, nên một chương trình khác có thể tắt Tray UI rồi gửi `GET /status?idle=9999` thay nó. Agent khi đó ngừng đếm giờ, không khóa Windows và không mở lại Tray UI; DNS và chặn app vẫn chạy. Thử mô phỏng ngày 28/12: `docs/measurements/m3/20261228-tray-gia`. Chưa vá.
- `app_start`/`app_stop` tính mọi app ngoài `C:\Windows` trong phiên của trẻ, kể cả app chạy nền (driver, cập nhật...). Lúc agent vừa khởi động, mọi app đang mở đều sinh `app_start` (máy thử: 36 app). Tắt agent thì app đang mở không có `app_stop`.
- `domain_query`: mỗi tên miền cấp hai ghi tối đa 1 lần / 10 phút, nên là "số lần ghé" chứ không phải số truy vấn DNS. Truy vấn nền của Windows (cập nhật, telemetry) cũng được tính.
- Xin thêm giờ: con bấm trên Tray UI, bố mẹ bấm "Cho +15 phút" trên web, máy con mở khóa; đã chạy qua Wi-Fi ngày 28 và 29/12.
- Đã chạy với server HTTPS/WSS trên máy Trình ngày 28/12 (`docs/measurements/M4_M5_hai_may.md`): lệnh cộng giờ, mất mạng, tắt server, service tự bật lại. Ngày 29/12 thử `wipe_data` trên hai máy: máy chủ 762 sự kiện còn 0, máy trẻ hết dữ liệu cũ.
- `wipe_data` lúc máy trẻ offline: có mạng lại, heartbeat có thể gửi sự kiện cũ lên trước khi WebSocket nhận lệnh xóa. Server bỏ các sự kiện có `ts` cũ hơn lúc bố mẹ bấm xóa (đã thử với server thật trên cùng máy). `ts` lấy theo đồng hồ Windows, nên nếu đồng hồ máy trẻ chạy nhanh hơn giờ thật thì server không nhận ra sự kiện cũ và vẫn lưu (thử ngày 28/12 với đồng hồ nhanh 1 ngày).
- Sau `wipe_data`, nhịp tim kế tiếp vẫn gửi `used_sec` của hôm nay, gồm cả phần dùng trước lúc xóa, nên tổng số phút hôm nay hiện lại trên web. Agent giữ bộ đếm để trẻ không được dùng lại từ đầu ngày, và trang của trẻ cần số này để khớp với giờ còn lại trên máy. Các ngày trước không quay lại.
- Agent chờ mỗi request gửi sự kiện tối đa 10 giây. Nếu server nhận được lô nhưng xử lý chậm hơn mức đó, lô cũ có thể được lưu sau khi agent đã báo xóa xong. Chưa gặp khi thử.
- Gỡ máy khỏi gia đình này rồi ghép đôi với gia đình khác: sự kiện chưa gửi và số phút hôm nay của gia đình cũ được gửi sang gia đình mới (thử với server thật ngày 28/12). Trước khi đổi gia đình nên bấm "Xóa dữ liệu của con" và đợi agent báo xong; việc này xóa sự kiện, không xóa số phút hôm nay.
- Xóa `agent.log` chỉ cắt file về rỗng, không ghi đè chỗ trên ổ đĩa (khác `agent_cache.db` có `secure_delete`).
- Lệnh khẩn trong số đo ngày 04/12: `lock_now` tới trạng thái `locked` có p50 1,06 giây, p95 1,10 giây, max 1,12 giây. Ngày 29/12 đo tới lúc màn hình Windows khóa thật: khoảng 2,7 giây, một lần; chu kỳ hỏi của Tray UI là 2 giây. Nguồn: `docs/measurements/m4m5_server_20261204-192907.txt`.
- Event lên server chậm tối đa 1 chu kỳ heartbeat (60 giây).
- Rút dây mạng đột ngột: agent cần tới ~60 giây (ping sau 30 giây im lặng + chờ pong 30 giây) mới biết WebSocket đã chết.
- Event chưa gửi không bao giờ bị tự xóa (kể cả quá 90 ngày) để không mất dữ liệu; mất mạng rất lâu thì bảng `events` lớn dần.
- App bị chặn vẫn chạy được tối đa ~2 giây trước khi bị đóng (quét mỗi 2 giây). Lần quét đầu sau khi khởi động phải tính SHA-256 mọi file exe đang chạy (máy thử: 44 file, 2,4 GB, 2-9 giây); các lần sau ~16 ms nhờ cache.
- Không chặn app nằm trong `C:\Windows` (vd `cmd.exe`) để tránh đóng nhầm tiến trình hệ thống. Chỉ quét phiên đang ngồi trước màn hình (không quét phiên Remote Desktop / người dùng khác).
- Đổi tên **và** sửa nội dung file exe thì cả tên lẫn SHA-256 đều khác, không nhận ra được.
- SafeSearch chỉ áp cho Google (.com, .com.vn), YouTube, Bing. DuckDuckGo và các máy tìm kiếm khác chưa ép.
- Không chạy chế độ ẩn: Tray UI không hỏi trạng thái quá 15 giây (trẻ tắt nó, hoặc chạy `console` mà không mở Tray UI) thì agent **ngừng ghi** hoạt động (`dns_log`, `domain_query`, `app_start`/`app_stop`) tới khi biểu tượng hiện lại. Việc chặn vẫn giữ (DNS vẫn chặn, app bị chặn vẫn bị đóng, `blocked_*` vẫn gửi bố mẹ, giờ vẫn đếm) để tắt Tray UI không thành cách thoát luật.
- Khóa máy do Tray UI gọi `LockWorkStation`. Trẻ tắt Tray UI thì service (SYSTEM) mở lại nó, tối đa 1 lần / 30 giây, bằng `CreateProcessAsUser` với quyền của người đang dùng máy. Nếu lúc đó máy đang khóa, service khóa Windows (`rundll32 user32.dll,LockWorkStation`) 10 giây/lần tới khi Tray UI chạy lại. Agent nhận ra Tray UI bị tắt chậm nhất 15 giây (`UI_TIMEOUT`). Đã kiểm bằng `test_tray_guard.py` và chạy `CreateProcessAsUser` bằng token của chính người dùng; ngày 29/12 chạy thật dạng service, tài khoản trẻ tắt Tray UI thì 16 giây sau service mở lại. Chạy `console` thì không tự khóa, để không khóa máy lúc lập trình hay chạy script đo.
- Lúc màn hình đang khóa, 5 phút đầu vẫn bị tính giờ (chỉ dựa vào idle).
- Quota và lịch theo giờ server (header `Date`, mỗi heartbeat), nên đổi giờ Windows không được thêm giờ. Riêng lúc máy khởi động mà chưa nối được server thì agent dùng giờ Windows, chỉnh **tiến** 1 ngày vẫn được quota mới. Đổi giờ Windows cần quyền Administrators; đổi trong BIOS thì không, nên đặt mật khẩu BIOS. Header `Date` không có chữ ký: chạy `http://` thì máy khác trong LAN sửa được.
- DNS proxy chỉ nghe UDP, không nghe TCP 53; không chặn được khi trẻ tự đổi DNS (cần quyền admin).
- DoH, proxy, VPN (M3 mục 2, 4): agent luôn chặn 46 tên miền trong mục `bypass` của `blocked_domains.json` (máy chủ DoH, tên miền báo Firefox tắt DoH `use-application-dns.net`, web proxy, trang VPN); mục này nằm ngoài 6 nhóm. Chính sách `DnsOverHttpsMode=off` (mục 5) tắt DoH trong Chrome, Edge và Firefox. Vẫn còn lọt: trình duyệt hay ứng dụng khác dùng DoH bằng địa chỉ IP, web proxy và VPN chưa có trong danh sách, VPN đã cài sẵn nối bằng địa chỉ IP, và proxy tự phân giải tên miền ở phía nó. Muốn chặn theo IP thì cần tường lửa (WFP), hiện chưa làm. Các lệnh `reg add` chưa chạy thử trên máy thật.
- Khóa HMAC đặt trong biến môi trường: tài khoản thường vẫn đọc được registry, nên ai đọc được khóa thì tự ký được policy giả. Nên đổi sang chữ ký khóa công khai (Ed25519).
- Token thiết bị chỉ được bảo vệ khi đã chạy lệnh `icacls` cho thư mục `private` (mục 5); quên bước này thì trẻ vẫn đọc được `agent_cache.db`.
- Server dựng lại từ đầu (policy_version quay về 1) thì agent bỏ qua vì phiên bản nhỏ hơn bản đang có.
- Bộ đếm được lưu mỗi 30 giây và lúc dừng bình thường. Khi tiến trình bị tắt đột ngột, thời gian chưa lưu có thể mất; lần thử ngày 28/12 ước tính hụt khoảng 4 giây.

Checklist phần cần thử trực tiếp, ảnh còn thiếu và các điểm cần chốt với nhóm nằm trong [bàn giao phần Trí](../docs/TRI-BAN-GIAO.md).
