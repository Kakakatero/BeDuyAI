# AI_USAGE - phần của Trí (agent Windows, đo mạng)

Cập nhật ngày 28/12/2026 theo nhánh `tich-hop`, sau commit `469cf73`.

## 1. Công cụ

- Claude Code (Anthropic), chạy trên máy Windows của Trí, model Claude Opus 5.5 theo khai báo ban đầu. Các commit `af5f2ae` và `469cf73` ngày 28/12 ghi `Co-Authored-By: Claude Opus 5.6`.
- Codex (OpenAI) hỗ trợ đối chiếu lịch sử commit, chạy lại test agent và cập nhật hai file khai báo AI ngày 28/12. Phiên này chỉ sửa tài liệu.
- Claude Code được dùng cho toàn bộ phần agent từ 11/2026 đến 12/2026.
- Giai đoạn đầu có 8 commit của nhánh `agent` trên GitHub (từ `4a335f6` ngày 16/11 tới `b98f497` ngày 04/12) đều có dòng `Co-Authored-By: Claude`, tức là có AI viết cùng. Các cập nhật sau đó được ghi tiếp trên nhánh `tich-hop`.

## 2. Cách làm việc với AI

- Ngay từ đầu Trí đặt quy tắc: comment tiếng Việt, ghi rõ tầng OSI ở mọi chỗ gọi mạng, chỉ giải thích bằng kiến thức đã học (IPv4/IPv6, subnet, OSI, HTTP, DNS), giao diện HTML + CSS thuần, không ghi cứng khóa hay mật khẩu trong code.
- Công việc chia theo phase. Mỗi phase AI viết code, test và giải thích ngắn; Trí chạy thử, hỏi lại, rồi quyết định commit và push.
- Trí phải cho phép trước mỗi việc có rủi ro: push lên GitHub, cài thêm gói (`websockets`), chạy server thật trên máy.

## 3. AI đã làm gì

| Phần | AI làm | Trí làm |
|---|---|---|
| Code agent: `agent_service.py`, `dns_proxy.py`, `quota_manager.py`, `app_monitor.py`, `local_cache.py`, `offline_handler.py`, `websocket_client.py`, `tray_ui.py`, `templates/` | Viết code theo yêu cầu từng phase | Đọc hiểu quota_manager.py, dns_proxy.py, phần ghép đôi trong offline_handler.py. Tự chạy agent và ghép đôi với web |
| Test: `test_rules.py`, `test_offline_handler.py`, `test_tls.py`, `test_wipe_data.py`, `test_private_data.py`, `test_tray_guard.py`, `test_bypass.py`, `test_heartbeat_usage.py`, `test_dns_ttl.py`, `test_server_clock.py` (71 test) | Viết test; từ 04/12 viết test trước rồi mới viết code. Codex chạy lại bộ test ngày 28/12 | Chạy test, đọc kết quả ở các đợt trước; cần đọc lại kết quả 71 test của đợt cập nhật này |
| Script đo `measure_dns.py`, `measure_resources.py`, `measure_with_server.py`, `measure_quota_accuracy.py`, `measure_f2.py`, `measure_clock.py` và CSV/TXT trong `docs/measurements/` | Viết script, chạy đo trên máy Trí, kiểm số liệu có hợp lý không; đối chiếu lại số đo F2 ngày 28/12 | Cho phép chạy; đã đọc 4 file .txt kết quả ban đầu, đối chiếu số trong M2 với file đo; cần đọc lại số đo F2 mới |
| Tài liệu: `agent/README.md`, M2, M3, M6, nháp mục 3.3 và 4.2 của `docs/BaoCao.md`, bảng STRIDE trong `docs/THREATMODEL.md`, hai file khai báo AI | Soạn, cập nhật theo code và ghi rõ giới hạn của từng phép thử | Đã đọc README mục 1–5, M2, M6;  |
| Rà soát: đối chiếu giao thức với server của Trình | Đề xuất, soạn sẵn | Quyết định gửi hay không |
| Quyết định thiết kế | Đưa phương án, nêu được mất | fail-closed khi mất mạng. Khi Tray UI bị tắt: AI đề xuất "ngừng ghi hoạt động, vẫn chặn" |

Các thay đổi cuối tháng 12 đã được đối chiếu khi cập nhật khai báo:

- `test_heartbeat_usage.py` kiểm tra heartbeat gửi số giây đã dùng và ngày sử dụng để server tổng hợp báo cáo.
- `c2e013e` sửa popup của agent theo giao diện web và bổ sung khai báo UTF-8 cho file thư viện trên Windows; `ed97ba7` giới hạn TTL, xóa cache DNS khi đổi luật và bổ sung 3 test trong `test_dns_ttl.py`.
- `af5f2ae` thay 39 miền nhóm người lớn bằng miền mô phỏng `.example`, giữ 232 mục trong 6 nhóm và đo lại F2. `469cf73` bổ sung nháp báo cáo, sửa bảng STRIDE và ghi nhận hạn chế giả Tray UI.
- Phần đối chiếu giờ máy chủ của M6 (`ServerClock`, `check_clock`), `test_server_clock.py` và bản mới của `measure_clock.py` do Claude Code viết ngày 28/12, Trí yêu cầu làm và bấm UAC cho lần đo đổi giờ. Trí cần đọc lại phần này.

## 4. Kiểm chứng phần AI viết

- Đợt 05/12 ghi nhận 59 test tự động đều qua. Ngày 28/12, Codex chạy lại 9 file test agent bằng Python trong `.venv`: `64 passed in 4.94s`. Lần chạy bỏ qua `agent/.pytest_cache`, tắt cache của pytest và dùng thư mục tạm mới vì cache/thư mục tạm cũ bị lỗi quyền truy cập. Đây là kết quả test tự động, chưa xác nhận việc cài và chạy service SYSTEM trên máy sạch.
- Với `wipe_data`, thư mục `private` và phần xử lý khi Tray UI tắt, test được viết trước và chạy cho đỏ rồi mới viết code.
- Để chắc test bắt được lỗi, AI cố ý sửa sai code trong một bản sao rồi chạy test: tắt kiểm chứng chỉ thì 5/6 test TLS đỏ, và cả bốn kiểu phá `wipe_data` đều bị test bắt. Ngày 28/12 làm tương tự với phần đối chiếu giờ: bỏ từng chỗ trong bốn chỗ sửa thì lần nào cũng có test đỏ.
- Chạy thật với server của Trình: ngày 22/11 và 29/11 chạy luồng web → ghép đôi → agent → web. Ngày 04/12 chạy server của Trình (bản `main`) trên máy Trí để đo lệnh khẩn, policy, `wipe_data`, tắt server, tắt agent.
- Giao thức WebSocket và lệnh khẩn được đối chiếu với mã server (`main.py`, `scripts/gia_lap_agent.py`).
- Đối chiếu file [F2 ngày 28/12](../docs/measurements/f2_block_20261228-101355.txt): chặn 48/50 miền (96%), trong đó 7 miền là mô phỏng `.example`; chỉ tính miền thật là 41/43 (95,3%); chặn nhầm 0/20 miền giáo dục. Hai miền game `agar.io` và `slither.io` còn lọt. Phiên cập nhật khai báo này dùng lại số đo đã lưu, không chạy đo F2 mới.
- Đọc [kết quả mô phỏng giả Tray UI ngày 28/12](../docs/measurements/m3/20261228-tray-gia/ket-qua.txt): Tray thật làm bộ đếm tăng 6 giây; Tray giả báo `idle=9999` làm bộ đếm không tăng. Khi trạng thái là `locked`, Tray giả vẫn báo thì không có lệnh khóa/mở lại Tray, còn khi không ai báo thì có 2 lệnh. Phép thử này cho thấy hạn chế của xử lý trạng thái Tray, chưa phải kết quả thử service SYSTEM bằng tài khoản trẻ riêng.

## 5. Chỗ AI làm sai và cách phát hiện

- Lần đo CPU/RAM đầu tiên ra 0% CPU và 4 MB RAM vì script đo nhầm `python.exe` của venv (chỉ là trình khởi chạy). Số vô lý nên phát hiện ngay; script đã được sửa để đo tiến trình con, rồi đo lại.
- Ở lần chạy thử đo policy, script sửa policy ngay sau heartbeat nên lần nào cũng rơi vào trường hợp tệ nhất (~60 giây). Đã thêm chờ ngẫu nhiên 0-60 giây trước mỗi lần sửa.
- Chạy với web thật mới thấy `applied_version` trên web trễ 1 heartbeat; lỗi đã sửa ở `2b0eb9c`.
- Gặp lỗi 422 thì để nguyên cả lô trong hàng đợi và lần sau gửi lại y hệt. Chỉ cần 1 sự kiện sai dạng là lần nào cũng 422, hàng đợi kẹt, không sự kiện nào sau nó lên được server. Sửa cùng ngày ở `95966fe`: gặp 422 thì chia đôi lô để tìm đúng sự kiện sai, chỉ bỏ sự kiện đó.
- Tài liệu M6 ghi lùi đồng hồ không được thêm giờ, nhưng lùi từ thứ 2 về Chủ nhật thì hạn mức tăng từ 60 lên 120 phút. Test cũ chỉ kiểm bộ đếm, không kiểm hạn mức, và lần đo 05/12 rơi vào thứ 7 nên không thấy. Phát hiện khi rà lại M6 ngày 28/12, đã sửa và thêm test.
- Bộ test Tray guard từng qua nhưng chưa phát hiện trường hợp một chương trình giả Tray UI tiếp tục báo trạng thái rảnh tay. Hạn chế này được ghi nhận ngày 28/12 và chưa vá; test qua không đủ để kết luận trẻ không thể vượt phần đếm giờ hoặc khóa máy.

## 6. Phần chưa kiểm chứng

- Chưa chạy với server https/wss thật trên máy của Trình: TLS mới thử bằng server giả trong test.
- Chưa cài thành Windows Service trên máy Windows sạch.
- Chưa xác nhận các lệnh cấu hình trình duyệt tắt DoH, chế độ Safe Mode with Networking và quyền thư mục cài đặt hoạt động đầy đủ trên máy sạch bằng tài khoản trẻ riêng.
- Chưa vá hạn chế giả Tray UI: bộ đếm và phần khóa máy có thể bị bỏ qua, dù DNS và chặn app vẫn chạy theo mô tả trong README. Cần bổ sung kiểm thử cho trường hợp này khi sửa code.
- F2 mới đo bằng tập thử tự soạn (`measure_f2.py`), chưa có phụ lục tập thử chính thức của đề. Từ 28/12, 7 miền nhóm người lớn trong tập thử là miền mô phỏng `.example`, nên chưa kiểm chứng việc chặn trang người lớn thật.
- Nháp báo cáo mục 3.3, 4.2 còn chờ hình 3.2 và 3.3; commit `469cf73` mới sửa bảng STRIDE, chưa cập nhật phần ASVS. Nội dung mới và kết quả test do AI hỗ trợ cần Trí đọc lại trước khi dùng trong bản nộp.
- Các mục còn lại ở phần "Giới hạn hiện tại" của `agent/README.md`.
