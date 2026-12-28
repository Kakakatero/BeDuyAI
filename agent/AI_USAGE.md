# AI_USAGE - phần của Trí (agent Windows, đo mạng)

## 1. Công cụ

- Claude Code (Anthropic), model Claude Opus 5.5, chạy trên máy Windows của Trí
- Dùng cho toàn bộ phần agent từ 11/2026 đến 12/2026.
- Cả 8 commit của nhánh `agent` trên GitHub (từ `4a335f6` ngày 16/11 tới `b98f497` ngày 04/12) đều có dòng `Co-Authored-By: Claude`, tức là có AI viết cùng.

## 2. Cách làm việc với AI

- Ngay từ đầu Trí đặt quy tắc: comment tiếng Việt, ghi rõ tầng OSI ở mọi chỗ gọi mạng, chỉ giải thích bằng kiến thức đã học (IPv4/IPv6, subnet, OSI, HTTP, DNS), giao diện HTML + CSS thuần, không ghi cứng khóa hay mật khẩu trong code.
- Công việc chia theo phase. Mỗi phase AI viết code, test và giải thích ngắn; Trí chạy thử, hỏi lại, rồi quyết định commit và push.
- Trí phải cho phép trước mỗi việc có rủi ro: push lên GitHub, cài thêm gói (`websockets`), chạy server thật trên máy.

## 3. AI đã làm gì

| Phần | AI làm | Trí làm |
|---|---|---|
| Code agent: `agent_service.py`, `dns_proxy.py`, `quota_manager.py`, `app_monitor.py`, `local_cache.py`, `offline_handler.py`, `websocket_client.py`, `tray_ui.py`, `templates/` | Viết code theo yêu cầu từng phase | Đọc hiểu quota_manager.py, dns_proxy.py, phần ghép đôi trong offline_handler.py. Tự chạy agent và ghép đôi với web |
| Test: `test_rules.py`, `test_offline_handler.py`, `test_tls.py`, `test_wipe_data.py`, `test_private_data.py`, `test_tray_guard.py`, `test_bypass.py` (59 test) | Viết test; từ 04/12 viết test trước rồi mới viết code | Chạy test, đọc kết quả |
| Script đo `measure_dns.py`, `measure_resources.py`, `measure_with_server.py` và CSV trong `docs/measurements/` | Viết script, chạy đo trên máy Trí, kiểm số liệu có hợp lý không | Cho phép chạy; Đã đọc 4 file .txt kết quả, đối chiếu số trong M2 với file đo |
| Tài liệu: `agent/README.md`, nháp M2, M6, file này | Soạn | Đã đọc README mục 1–5, M2, M6 |
| Rà soát: tiến độ GitHub, đối chiếu giao thức với server của Trình, tin nhắn cho Trình | Đề xuất, soạn sẵn | Quyết định gửi hay không |
| Quyết định thiết kế | Đưa phương án, nêu được mất | Nhóm chọn fail-closed khi mất mạng. Khi Tray UI bị tắt: AI đề xuất "ngừng ghi hoạt động, vẫn chặn", Trí đồng ý vì nếu agent dừng hẳn thì trẻ chỉ cần tắt Tray UI là thoát luật |

## 4. Kiểm chứng phần AI viết

- 59 test tự động (`cd agent && python -m pytest`) đều qua ngày 05/12.
- Với `wipe_data`, thư mục `private` và phần xử lý khi Tray UI tắt, test được viết trước và chạy cho đỏ rồi mới viết code.
- Để chắc test bắt được lỗi, AI cố ý sửa sai code trong một bản sao rồi chạy test: tắt kiểm chứng chỉ thì 5/6 test TLS đỏ, và cả bốn kiểu phá `wipe_data` đều bị test bắt.
- Chạy thật với server của Trình: ngày 22/11 và 29/11 chạy luồng web → ghép đôi → agent → web. Ngày 04/12 chạy server của Trình (bản `main`) trên máy Trí để đo lệnh khẩn, policy, `wipe_data`, tắt server, tắt agent.
- Giao thức WebSocket và lệnh khẩn được đối chiếu với mã server (`main.py`, `scripts/gia_lap_agent.py`).

## 5. Chỗ AI làm sai và cách phát hiện

- Lần đo CPU/RAM đầu tiên ra 0% CPU và 4 MB RAM vì script đo nhầm `python.exe` của venv (chỉ là trình khởi chạy). Số vô lý nên phát hiện ngay; script đã được sửa để đo tiến trình con, rồi đo lại.
- Ở lần chạy thử đo policy, script sửa policy ngay sau heartbeat nên lần nào cũng rơi vào trường hợp tệ nhất (~60 giây). Đã thêm chờ ngẫu nhiên 0-60 giây trước mỗi lần sửa.
- Chạy với web thật mới thấy `applied_version` trên web trễ 1 heartbeat; lỗi đã sửa ở `2b0eb9c`.
- gặp lỗi 422 thì để nguyên cả lô trong hàng đợi và lần sau gửi lại y hệt. Chỉ cần 1 sự kiện sai dạng là lần nào cũng 422, hàng đợi kẹt, không sự kiện nào sau nó lên được server. Sửa cùng ngày ở `95966fe`: gặp 422 thì chia đôi lô để tìm đúng sự kiện sai, chỉ bỏ sự kiện đó.

## 6. Phần chưa kiểm chứng

- Chưa chạy với server https/wss thật trên máy của Trình: TLS mới thử bằng server giả trong test.
- Chưa cài thành Windows Service trên máy Windows sạch.
- F2 mới đo bằng tập thử tự soạn (`measure_f2.py`), chưa có phụ lục tập thử chính thức của đề. Từ 28/12, 7 miền nhóm người lớn trong tập thử là miền mô phỏng `.example`, nên chưa kiểm chứng việc chặn trang người lớn thật.
- Các mục còn lại ở phần "Giới hạn hiện tại" của `agent/README.md`.
