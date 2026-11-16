# BeDuyAI Agent (Windows)

Phần chạy trên máy của trẻ. Người phụ trách: **Trí**. Server FastAPI: Trình. Dashboard: Duy.

```
Trình duyệt ──DNS/UDP 53──► dns_proxy (127.0.0.1:53, [::1]:53) ──► 8.8.8.8:53
                                   │ chặn → NXDOMAIN
agent_service.py (SYSTEM) ──HTTP GET /policy + POST /events mỗi 60s──► Server FastAPI
        │                 ◄══ WebSocket /ws/agent (luôn mở, server đẩy lệnh khẩn) ══
        ▲  HTTP 127.0.0.1:47800 /status (token cục bộ)
tray_ui.py (quyền user của trẻ) ─ biểu tượng khay + popup HTML/CSS
```

| File | Việc | Mạng |
|---|---|---|
| `agent_service.py` | Windows Service: heartbeat, áp policy, đếm giờ, quét app, API nội bộ cho Tray | HTTP(S)/TCP, loopback |
| `dns_proxy.py` | Chặn miền (cả miền con), SafeSearch bằng CNAME, ghi log mọi truy vấn, chuyển tiếp miền hợp lệ | DNS/UDP 53 |
| `app_monitor.py` | Liệt kê tiến trình (psutil), SHA-256 file exe, đóng app bị chặn | không |
| `quota_manager.py` | Đếm giờ bằng `time.monotonic()`, nhắc 10/5/1 phút, ân hạn 60 giây, lịch 7×48 | không |
| `local_cache.py` | SQLite: policy đã lưu, hàng đợi event (event_id không trùng), log DNS; tự xóa sau 90 ngày | không |
| `offline_handler.py` | Gọi server, biết đang online/offline, gửi bù event theo lô 100 (chống trùng bằng `event_id`) | HTTP(S)/TCP |
| `websocket_client.py` | Nhận lệnh khẩn (khóa ngay, cộng giờ), trả lời processing/applied/failed, tự kết nối lại | WebSocket/TCP |
| `tray_ui.py` + `templates/` | Biểu tượng khay, thông báo, popup HTML + CSS thuần | HTTP tới 127.0.0.1 |
| `blocked_domains.json` | 232 miền, 6 nhóm | |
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
| `server_ca_file` | Đường dẫn file chứng chỉ (.pem) của server khi dùng HTTPS tự ký. Có giá trị thì agent **chỉ** tin chứng chỉ này (pinning) |
| `device_id` | Mã thiết bị (sau này lấy từ bước ghép đôi) |
| `heartbeat_interval` | Số giây giữa 2 lần GET /policy (đề yêu cầu policy có hiệu lực ≤ 60 giây) |
| `dns_upstream` | DNS thật để chuyển tiếp miền hợp lệ |
| `dns_port` | Cổng DNS proxy, mặc định 53 |
| `local_api_port` | Cổng API nội bộ giữa Service và Tray UI (chỉ nghe 127.0.0.1) |
| `data_dir` | Nơi lưu `agent_cache.db`, `agent.log`, `local_token` |
| `default_policy` | Policy dùng khi chưa từng nhận policy từ server (mặc định 6-11 tuổi: chặn cả 6 nhóm, 60/120 phút) |

Thông tin bí mật **không** ghi vào file code, mà đặt bằng biến môi trường:

| Biến | Ý nghĩa |
|---|---|
| `BEDUYAI_POLICY_KEY` | Khóa bí mật dùng chung với server để kiểm tra chữ ký HMAC của policy. Không có thì agent từ chối mọi policy mới |
| `BEDUYAI_DEVICE_TOKEN` | Token thiết bị, gửi trong header `Authorization: Bearer ...` |
| `BEDUYAI_DATA_DIR` | (Tùy chọn) đổi thư mục dữ liệu, tiện khi thử nghiệm |

## 3. Chạy thử (chế độ console, không cần cài service)

Cửa sổ 1 — agent:

```bash
set BEDUYAI_POLICY_KEY=khoa-bi-mat-chung-voi-server
set BEDUYAI_DEVICE_TOKEN=token-thiet-bi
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
sqlite3 C:\ProgramData\BeDuyAI\agent_cache.db "SELECT * FROM dns_log ORDER BY ts DESC LIMIT 20"
```

Thử chặn app đã đổi tên (câu hỏi vấn đáp "đổi notepad.exe thành game.exe"):

1. Lấy SHA-256 của file: `certutil -hashfile C:\Windows\System32\PING.EXE SHA256`.
2. Cho vào policy: `"blocked_apps": [{"name": "pinggame.exe", "sha256": "<mã vừa lấy>", "label": "Ping Game"}]`.
3. Chép `PING.EXE` ra Desktop, đổi tên thành `game.exe`, chạy `game.exe -n 60 127.0.0.1`.
4. Trong ~2 giây tiến trình bị đóng, Tray UI báo "đã đổi tên thành game.exe nhưng vẫn nhận ra nhờ mã SHA-256".
   `ping.exe` gốc trong `C:\Windows` vẫn chạy bình thường (agent không đụng tới thư mục Windows).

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

```bash
pywin32_postinstall -install
```

```bash
python agent_service.py install
```

Đặt biến môi trường riêng cho service (service không đọc biến `set` ở cửa sổ dòng lệnh):

```bash
reg add HKLM\SYSTEM\CurrentControlSet\Services\BeDuyAIAgent /v Environment /t REG_MULTI_SZ /d "BEDUYAI_POLICY_KEY=khoa-bi-mat\0BEDUYAI_DEVICE_TOKEN=token-thiet-bi" /f
```

Tự khởi động lại khi bị tắt (Service Recovery Options của SCM), và tự chạy khi bật máy:

```bash
sc failure BeDuyAIAgent reset= 86400 actions= restart/5000/restart/5000/restart/5000
```

```bash
sc config BeDuyAIAgent start= auto
```

```bash
python agent_service.py start
```

Chỉ SYSTEM và Administrators được ghi thư mục dữ liệu, tài khoản thường (trẻ) chỉ được đọc (SID dùng được trên mọi ngôn ngữ Windows):

```bash
icacls C:\ProgramData\BeDuyAI /inheritance:r /grant:r *S-1-5-18:(OI)(CI)F *S-1-5-32-544:(OI)(CI)F *S-1-5-32-545:(OI)(CI)RX
```

Tray UI: tạo shortcut tới `pythonw tray_ui.py` trong thư mục Startup của tài khoản trẻ (`Win+R` → `shell:startup`).
Tài khoản của trẻ **không** được thuộc nhóm Administrators.

Log: `C:\ProgramData\BeDuyAI\agent.log`. Gỡ: `python agent_service.py stop` rồi `python agent_service.py remove`.

## 6. Hợp đồng dữ liệu với server (cần chốt với Trình)

### Trả lời mục 8 trong `GIAO-TIEP-AGENT.md` của Trình

1. `policy_id` = `policy_version` dạng chuỗi (`"3"`): **đồng ý**, agent đã đổi theo.
2. Agent hỏi `GET /policy` **60 giây/lần** (khóa `heartbeat_interval` trong `config.json`), chính lần hỏi này là heartbeat nên không cần `POST /heartbeat` riêng.
3. `duration_sec` của app: một `app_stop` mang **tổng số giây** của lần chạy đó (từ lúc mở tới lúc tắt). Agent chưa gửi `app_start`/`app_stop`, sẽ làm tiếp.
4. Lệnh khẩn dưới 5 giây: **có cần**. Phía agent đã làm xong WebSocket (đo được 0,6-1,0 giây), chỉ chờ server có `/ws/agent`.

### Chỗ server hiện tại (ngày 16/11) chưa khớp với agent

Đã chạy thử agent gọi server bản `main.py` mới nhất:

| Việc | Agent gửi | Server hiện tại | Kết quả |
|---|---|---|---|
| Xác thực | `Authorization: Bearer <token thiết bị>` | cookie `session` của phụ huynh | 401 |
| `GET /policy` | cần `{"policy": {...}, "signature"}` | trả policy phẳng, không ký | agent bỏ qua (thiếu chữ ký) |
| `POST /events` | 1 lô `{"device_id", "events": [...]}` | từng event một | 422 |
| Chống trùng | `event_id` (uuid4) | hash của 7 trường | cả hai đều chống được gửi lại; nhưng hash 7 trường gộp nhầm 2 lần chặn thật cùng 1 giây, nên đề nghị dùng `event_id` |
| Lệnh khẩn | WebSocket `/ws/agent` | chưa có | 404 |

Agent **không** đăng nhập bằng mật khẩu phụ huynh (để mật khẩu trên máy của trẻ là trẻ đọc được). Mấy việc ở bảng trên đều nằm trong danh sách tuần 3 của Trình (token thiết bị, HMAC, WebSocket), nên chờ server làm xong rồi chạy thử lại.

Lưu ý: khi chưa ghép đôi, `child_id` trong `default_policy` là `null`, server sẽ từ chối event (422). Sau khi có ghép đôi, server phải gửi `child_id` trong policy.

**Heartbeat** — `GET /policy?device_id=win-01&applied_version=3`, header `Authorization: Bearer <token>`. Server trả:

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

- `blocked_apps`: chặn nếu khớp **tên** hoặc **SHA-256** (một trong hai). `allowed_apps`: chỉ theo SHA-256 (cho phép theo tên thì đổi tên là lọt), ưu tiên hơn `blocked_apps`.
- `safesearch`: thiếu khóa này thì agent coi như `true`.

- `signature = HMAC-SHA256(BEDUYAI_POLICY_KEY, json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))`.
- Agent chỉ áp dụng khi `policy_version` **lớn hơn** bản đang có và chữ ký đúng.
- `schedule`: `null` hoặc 7 chuỗi (Thứ 2 → Chủ nhật), mỗi chuỗi 48 ký tự `1`/`0` (ô 30 phút).
- `applied_version` cho server biết agent đang áp dụng bản nào (dùng để đo độ trễ policy).

**Gửi event** — `POST /events`, header `Authorization: Bearer <token>`. Gửi sau mỗi heartbeat thành công, mỗi lô tối đa 100 event (cũ nhất trước). Mỗi event đúng 7 trường của đề + `event_id`:

```json
{"device_id": "win-01", "events": [
  {"event_id": "uuid4", "ts": "2026-11-13T07:00:00+00:00", "device_id": "win-01", "child_id": "an",
   "type": "blocked_domain", "subject": "facebook.com", "duration_sec": 0, "policy_id": "4"}
]}
```

- Server trả 200 + JSON (vd `{"accepted": 98, "duplicates": 2}`). Agent chỉ đánh dấu "đã gửi" khi nhận 200.
- Cột `event_id` trên server phải **UNIQUE**, gặp trùng thì bỏ qua (không báo lỗi): nếu câu trả lời bị mất trên đường về, agent gửi lại cả lô.
- Event do lệnh khẩn sinh ra: `locked` với subject `parent`; `override_granted` với subject `add_time`, `duration_sec` = số giây được cộng.

**Lệnh khẩn** — WebSocket `ws://<server>/ws/agent?device_id=win-01` (`wss://` nếu server dùng https), header `Authorization: Bearer <token>`.
FastAPI: `@app.websocket("/ws/agent")`. Phải cài `pip install "uvicorn[standard]"`: uvicorn trần không có thư viện WebSocket nên trả 404 cho mọi kết nối WebSocket.

Server gửi xuống, ký HMAC giống policy (`signature = HMAC-SHA256(BEDUYAI_POLICY_KEY, canonical JSON của command)`):

```json
{"command": {"command_id": "c-17", "type": "lock_now"}, "signature": "<hex>"}
{"command": {"command_id": "c-18", "type": "add_time", "minutes": 15}, "signature": "<hex>"}
```

Mỗi lệnh agent trả lời 2 tin nhắn:

```json
{"command_id": "c-17", "status": "processing", "detail": ""}
{"command_id": "c-17", "status": "applied", "detail": "đã khóa máy"}
```

- `status`: `processing` (đang xử lý) rồi `applied` (đã áp dụng) hoặc `failed` (thất bại; `detail` ghi lý do: sai chữ ký, lệnh lạ, `minutes` ngoài 1-240).
- `command_id` phải duy nhất. Agent nhớ 200 lệnh gần nhất: nhận lại lệnh cũ thì trả `applied` + "lệnh này đã áp dụng trước đó", không cộng giờ 2 lần. Vì vậy server nên gửi lại các lệnh chưa nhận được `applied`/`failed` khi agent kết nối lại.
- `lock_now`: khóa tới khi bố mẹ gửi `add_time` hoặc sang ngày mới. `add_time`: cộng giờ cho hôm nay và mở khóa nếu đang bị bố mẹ khóa; nếu đang ngoài khung giờ thì máy vẫn khóa (`detail` báo rõ).

## 7. Khi mất mạng (nhóm chọn fail-closed)

Có sự cố thì luật vẫn giữ nguyên, không bao giờ "mở toang":

- Mất kết nối server: dùng policy đã lưu trong SQLite, vẫn chặn web/app, vẫn đếm giờ. Event xếp hàng, có mạng lại thì gửi bù ở heartbeat kế tiếp. WebSocket tự kết nối lại (thử sau 5, 10, 20... tối đa 60 giây).
- Chưa từng nhận policy: dùng `default_policy` (6-11 tuổi, chặn cả 6 nhóm).
- Agent bị tắt: Windows vẫn hỏi DNS ở 127.0.0.1 mà không ai trả lời nên không vào được web; SCM bật lại service sau 5 giây.
- Đổi lại: lúc mất mạng, lệnh khẩn của bố mẹ (cộng giờ) không tới được.

## 8. Giới hạn hiện tại (Phase 3)

- Chưa có event `app_start`/`app_stop`/`domain_query` cho báo cáo top 10 (log DNS mới nằm trong SQLite của máy).
- Chưa có nút "Xin thêm giờ" (`unlock_request`) trong popup (bố mẹ vẫn cộng giờ được bằng lệnh `add_time`).
- Lệnh khẩn có hiệu lực trong ~1 giây (đo được: `lock_now` tới trạng thái `locked` 0,6-1,0 giây); màn hình khóa thêm tối đa 2 giây vì Tray UI hỏi trạng thái 2 giây/lần.
- Event lên server chậm tối đa 1 chu kỳ heartbeat (60 giây).
- Rút dây mạng đột ngột: agent cần tới ~60 giây (ping sau 30 giây im lặng + chờ pong 30 giây) mới biết WebSocket đã chết.
- Event chưa gửi không bao giờ bị tự xóa (kể cả quá 90 ngày) để không mất dữ liệu; mất mạng rất lâu thì bảng `events` lớn dần.
- App bị chặn vẫn chạy được tối đa ~2 giây trước khi bị đóng (quét mỗi 2 giây). Lần quét đầu sau khi khởi động phải tính SHA-256 mọi file exe đang chạy (máy thử: 44 file, 2,4 GB, 2-9 giây); các lần sau ~16 ms nhờ cache.
- Không chặn app nằm trong `C:\Windows` (vd `cmd.exe`) để tránh đóng nhầm tiến trình hệ thống. Chỉ quét phiên đang ngồi trước màn hình (không quét phiên Remote Desktop / người dùng khác).
- Đổi tên **và** sửa nội dung file exe thì cả tên lẫn SHA-256 đều khác, không nhận ra được.
- SafeSearch chỉ áp cho Google (.com, .com.vn), YouTube, Bing. DuckDuckGo và các máy tìm kiếm khác chưa ép.
- Khóa máy do Tray UI gọi `LockWorkStation`: trẻ tắt Tray UI thì không bị khóa màn hình (DNS vẫn chặn, giờ vẫn đếm). Service chưa tự mở lại Tray UI.
- Lúc màn hình đang khóa, 5 phút đầu vẫn bị tính giờ (chỉ dựa vào idle).
- Chỉnh đồng hồ **tiến** 1 ngày sẽ được quota mới (lùi thì không). Cần đối chiếu giờ server.
- DNS proxy chỉ nghe UDP, không nghe TCP 53; không chặn được DoH (DNS qua HTTPS) hay khi trẻ tự đổi DNS (cần quyền admin).
- Khóa HMAC và token đặt trong biến môi trường: tài khoản thường vẫn đọc được registry. Nên chuyển sang DPAPI.
- Server dựng lại từ đầu (policy_version quay về 1) thì agent bỏ qua vì phiên bản nhỏ hơn bản đang có.
