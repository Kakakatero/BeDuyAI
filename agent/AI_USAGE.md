# AI_USAGE - phần của Trí (agent Windows, đo mạng)

Cập nhật ngày 28/12/2026 theo nhánh `tich-hop`, nền `1311fcf`. Đợt hoàn thiện tài liệu nằm ở commit ngay sau đó.

## 1. Công cụ

- Claude Code (Anthropic), chạy trên máy Windows của Trí, model Claude Opus 5.5 theo khai báo ban đầu. Các commit `af5f2ae` và `469cf73` ngày 28/12 ghi `Co-Authored-By: Claude Opus 5.6`.
- Codex (OpenAI) hỗ trợ đối chiếu lịch sử commit, chạy lại test agent và cập nhật khai báo AI ngày 28/12. Đợt tiếp theo trên nền `1311fcf` hoàn thiện tài liệu phần Trí, đối chiếu số đo đã lưu và chạy lại đủ test agent; không sửa mã nguồn.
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
| Test: `test_rules.py`, `test_offline_handler.py`, `test_tls.py`, `test_wipe_data.py`, `test_private_data.py`, `test_tray_guard.py`, `test_bypass.py`, `test_heartbeat_usage.py`, `test_dns_ttl.py`, `test_server_clock.py`, `test_command_startup.py`, `test_wipe_race.py`, `test_policy_sync.py` (119 test) và `tests/test_agent_voi_server.py` (4 kịch bản agent thật với server thật) | Viết test; từ 04/12 viết test trước rồi mới viết code. Codex chạy lại bộ 71 test ngày 28/12, Claude Code thêm 48 test khi sửa 4 lỗi cùng ngày | Chạy test, đọc kết quả ở các đợt trước; cần đọc lại các test mới |
| Script đo `measure_dns.py`, `measure_resources.py`, `measure_with_server.py`, `measure_quota_accuracy.py`, `measure_f2.py`, `measure_clock.py` và CSV/TXT trong `docs/measurements/` | Viết script, chạy đo trên máy Trí, kiểm số liệu có hợp lý không; đối chiếu lại số đo F2 ngày 28/12 | Cho phép chạy; đã đọc 4 file .txt kết quả ban đầu, đối chiếu số trong M2 với file đo; cần đọc lại số đo F2 mới |
| Tài liệu các đợt trước: `agent/README.md`, M2, M3, M6, nháp mục 3.3 và 4.2 của `docs/BaoCao.md`, bảng STRIDE trong `docs/THREATMODEL.md`, hai file khai báo AI | Soạn, cập nhật theo code và ghi rõ giới hạn của từng phép thử | Đã đọc README mục 1–5, M2, M6; cần đọc lại nội dung mới |
| Hoàn thiện tài liệu ngày 28/12 trên nền `1311fcf`: mục 5.2/5.4 và rà mục 3.3 của báo cáo; M3/M4.3/M5 và nhận xét M2/M4 của phụ lục; README agent, M3 chi tiết, `docs/TRI-BAN-GIAO.md`, biên bản kiểm tra và file khai báo này | Codex viết bằng tiếng Việt theo cách xưng nhóm, lấy số từ CSV/TXT, phân biệt test logic với thử thật; ghi rõ phần cần người thử và ghi chú nhờ Trình/Duy cập nhật phần của họ | Yêu cầu hoàn thiện phần việc có thể làm trên máy; còn cần đọc lại, chụp ảnh, thử service/tài khoản trẻ và đo qua Wi-Fi |
| Rà soát: đối chiếu giao thức với server của Trình | Đề xuất, soạn sẵn | Quyết định gửi hay không |
| Quyết định thiết kế | Đưa phương án, nêu được mất | fail-closed khi mất mạng. Khi Tray UI bị tắt: AI đề xuất "ngừng ghi hoạt động, vẫn chặn" |

Các thay đổi cuối tháng 12 đã được đối chiếu khi cập nhật khai báo:

- `test_heartbeat_usage.py` kiểm tra heartbeat gửi số giây đã dùng và ngày sử dụng để server tổng hợp báo cáo.
- `c2e013e` sửa popup của agent theo giao diện web và bổ sung khai báo UTF-8 cho file thư viện trên Windows; `ed97ba7` giới hạn TTL, xóa cache DNS khi đổi luật và bổ sung 3 test trong `test_dns_ttl.py`.
- `af5f2ae` thay 39 miền nhóm người lớn bằng miền mô phỏng `.example`, giữ 232 mục trong 6 nhóm và đo lại F2. `469cf73` bổ sung nháp báo cáo, sửa bảng STRIDE và ghi nhận hạn chế giả Tray UI.
- Phần đối chiếu giờ máy chủ của M6 (`ServerClock`, `check_clock`), `test_server_clock.py` và bản mới của `measure_clock.py` do Claude Code viết ngày 28/12, Trí yêu cầu làm và bấm UAC cho lần đo đổi giờ. Trí cần đọc lại phần này.
- Đợt sửa 4 lỗi trên nền `c25dbdc` ngày 28/12: Trí giao danh sách lỗi và yêu cầu cho từng lỗi, Claude Code viết test tái hiện rồi sửa code, Codex soát lại bản sửa (`/codex:adversarial-review`). Bốn lỗi: lệnh khóa/cộng giờ tới trước nhịp đếm đầu tiên bị mất; `wipe_data` sót dữ liệu trong RAM và để dữ liệu cũ quay lại; mặc định của agent (60 phút) lệch server (120 phút); ân hạn hụt 1 giây. Không sửa file của server và Dashboard. Trí cần đọc lại toàn bộ thay đổi trong `agent_service.py`, `quota_manager.py`, `dns_proxy.py`, `local_cache.py`, `offline_handler.py`, `websocket_client.py`, `app_monitor.py`.

## 4. Kiểm chứng phần AI viết

- Đợt 05/12 ghi nhận 59 test tự động đều qua. Ngày 28/12, Codex chạy lại 9 file test agent bằng Python trong `.venv`: `64 passed in 4.94s`. Lần chạy bỏ qua `agent/.pytest_cache`, tắt cache của pytest và dùng thư mục tạm mới vì cache/thư mục tạm cũ bị lỗi quyền truy cập. Đây là kết quả test tự động, chưa xác nhận việc cài và chạy service SYSTEM trên máy sạch.
- Đợt hoàn thiện tài liệu trên nền `1311fcf`, Codex chạy lại đủ 10 file test agent: `71 passed in 7.93s`. Lệnh chuẩn lúc đầu lỗi quyền khi pytest quét `.pytest_cache`; bỏ qua cache thì gặp thư mục tạm pytest cũ cũng bị lỗi quyền. Lần chạy thành công dùng `-p no:cacheprovider --ignore=.pytest_cache --basetemp <thư mục tạm mới> --tb=short`, không đổi quyền hệ thống. Chi tiết và đối chiếu CSV nằm trong [biên bản kiểm tra](../docs/measurements/kiem-tra-tri-20261228.txt).
- Đợt sửa 4 lỗi: trước khi sửa, 71 test agent và 5 kịch bản tích hợp đều qua; các test mới đỏ đúng chỗ lỗi. Sau khi sửa: `119 passed` (agent), `5 passed` (`tests/test_tich_hop.py`), `4 passed` (`tests/test_agent_voi_server.py`), `97 passed` (`tests/test_server.py`). Phá lại 32 chỗ vừa sửa trong bản sao, chỗ nào cũng có ít nhất 1 test đỏ. `.venv` thiếu gói `cryptography` nên lần chạy tích hợp mượn bản đã có sẵn trong Python của máy, không cài thêm.
- Chạy agent thật theo đồng hồ thật, đo từ lúc báo ân hạn tới lúc báo khóa: bản cũ 59,49 giây, bản mới 60,46 giây (một lần đo mỗi bản, đọc trạng thái mỗi 0,05 giây).
- Với `wipe_data`, thư mục `private` và phần xử lý khi Tray UI tắt, test được viết trước và chạy cho đỏ rồi mới viết code.
- Để chắc test bắt được lỗi, AI cố ý sửa sai code trong một bản sao rồi chạy test: tắt kiểm chứng chỉ thì 5/6 test TLS đỏ, và cả bốn kiểu phá `wipe_data` đều bị test bắt. Ngày 28/12 làm tương tự với phần đối chiếu giờ: bỏ từng chỗ trong bốn chỗ sửa thì lần nào cũng có test đỏ.
- Chạy thật với server của Trình: ngày 22/11 và 29/11 chạy luồng web → ghép đôi → agent → web. Ngày 04/12 chạy server của Trình (bản `main`) trên máy Trí để đo lệnh khẩn, policy, `wipe_data`, tắt server, tắt agent.
- Giao thức WebSocket và lệnh khẩn được đối chiếu với mã server (`main.py`, `scripts/gia_lap_agent.py`).
- Đối chiếu file [F2 ngày 28/12](../docs/measurements/f2_block_20261228-101355.txt): chặn 48/50 miền (96%), trong đó 7 miền là mô phỏng `.example`; chỉ tính miền thật là 41/43 (95,3%); chặn nhầm 0/20 miền giáo dục. Hai miền game `agar.io` và `slither.io` còn lọt. Phiên cập nhật khai báo này dùng lại số đo đã lưu, không chạy đo F2 mới.
- Đọc [kết quả mô phỏng giả Tray UI ngày 28/12](../docs/measurements/m3/20261228-tray-gia/ket-qua.txt): Tray thật làm bộ đếm tăng 6 giây; Tray giả báo `idle=9999` làm bộ đếm không tăng. Khi trạng thái là `locked`, Tray giả vẫn báo thì không có lệnh khóa/mở lại Tray, còn khi không ai báo thì có 2 lệnh. Phép thử này cho thấy hạn chế của xử lý trạng thái Tray, chưa phải kết quả thử service SYSTEM bằng tài khoản trẻ riêng.
- Đợt hoàn thiện này dùng lại số đo F1/F2/M3/M4/M5/M6 đã lưu, tính lại các bảng liên quan từ CSV và đối chiếu với TXT. Không chạy lại phép đo mạng hoặc đổi giờ Windows. Đối chiếu `measure_with_server.py` cho thấy phép khóa dừng ở trạng thái `locked`, khởi động lại agent do script thực hiện; đã sửa mô tả để không coi đó là màn hình khóa thật hoặc SCM tự phục hồi.

## 5. Chỗ AI làm sai và cách phát hiện

- Lần đo CPU/RAM đầu tiên ra 0% CPU và 4 MB RAM vì script đo nhầm `python.exe` của venv (chỉ là trình khởi chạy). Số vô lý nên phát hiện ngay; script đã được sửa để đo tiến trình con, rồi đo lại.
- Ở lần chạy thử đo policy, script sửa policy ngay sau heartbeat nên lần nào cũng rơi vào trường hợp tệ nhất (~60 giây). Đã thêm chờ ngẫu nhiên 0-60 giây trước mỗi lần sửa.
- Chạy với web thật mới thấy `applied_version` trên web trễ 1 heartbeat; lỗi đã sửa ở `2b0eb9c`.
- Gặp lỗi 422 thì để nguyên cả lô trong hàng đợi và lần sau gửi lại y hệt. Chỉ cần 1 sự kiện sai dạng là lần nào cũng 422, hàng đợi kẹt, không sự kiện nào sau nó lên được server. Sửa cùng ngày ở `95966fe`: gặp 422 thì chia đôi lô để tìm đúng sự kiện sai, chỉ bỏ sự kiện đó.
- Tài liệu M6 ghi lùi đồng hồ không được thêm giờ, nhưng lùi từ thứ 2 về Chủ nhật thì hạn mức tăng từ 60 lên 120 phút. Test cũ chỉ kiểm bộ đếm, không kiểm hạn mức, và lần đo 05/12 rơi vào thứ 7 nên không thấy. Phát hiện khi rà lại M6 ngày 28/12, đã sửa và thêm test.
- Bộ test Tray guard từng qua nhưng chưa phát hiện trường hợp một chương trình giả Tray UI tiếp tục báo trạng thái rảnh tay. Hạn chế này được ghi nhận ngày 28/12 và chưa vá; test qua không đủ để kết luận trẻ không thể vượt phần đếm giờ hoặc khóa máy.
- Khi sửa `wipe_data`, bản đầu của Claude Code vẫn còn lỗi mà Codex tìm ra: app tắt ngay trước lúc xóa vẫn sinh `app_stop`, sự kiện `domain_query` ghi giờ lúc lưu thay cho giờ truy vấn, lệnh xóa và mã "đã làm" nằm ở hai giao dịch. Đã thêm test đỏ cho từng lỗi rồi sửa. Một test chống lẫn ngày của nhịp tim lúc đầu phụ thuộc may rủi, phá code mà không đỏ; đã viết lại cho chắc chắn.
- README agent và M3 từng ghi web chưa có nút cộng giờ thật hoặc cấu hình `blocked_apps`, dù mã Dashboard hiện đã nối API. Đợt hoàn thiện này sửa lại tài liệu phần Trí sau khi đọc mã; chưa coi việc đọc mã là nghiệm thu thao tác trên web và máy trẻ.

## 6. Phần chưa kiểm chứng

- Đợt sửa 4 lỗi mới chạy bằng test tự động và agent chạy trong tiến trình thường. Chưa thử với service SYSTEM, màn hình khóa thật, đổi máy qua Wi-Fi. Các giới hạn tìm thấy mà chưa sửa ghi ở mục 8 của `agent/README.md`.
- Chưa chạy với server https/wss thật trên máy của Trình: TLS mới thử bằng server giả trong test.
- Chưa cài thành Windows Service trên máy Windows sạch.
- Chưa xác nhận các lệnh cấu hình trình duyệt tắt DoH, chế độ Safe Mode with Networking và quyền thư mục cài đặt hoạt động đầy đủ trên máy sạch bằng tài khoản trẻ riêng.
- Chưa vá hạn chế giả Tray UI: bộ đếm và phần khóa máy có thể bị bỏ qua, dù DNS và chặn app vẫn chạy theo mô tả trong README. Cần bổ sung kiểm thử cho trường hợp này khi sửa code.
- F2 mới đo bằng tập thử tự soạn (`measure_f2.py`), chưa có phụ lục tập thử chính thức của đề. Từ 28/12, 7 miền nhóm người lớn trong tập thử là miền mô phỏng `.example`, nên chưa kiểm chứng việc chặn trang người lớn thật.
- Mục 3.3, 4.2 và phần mới 5.2, 5.4 cần Trí đọc lại; Hình 3.2, 3.3 chưa có ảnh thật. Phần ASVS và tài liệu giao tiếp của Trình còn mô tả cũ; đã ghi chú trong bàn giao để Trí trao đổi, chưa gửi tin nhắn hay sửa phần của Trình. File khai báo chung `docs/AI_USAGE.md` của Duy cũng còn cần cập nhật theo đợt này.
- Danh sách việc cần người thử, cần máy Trình và cần chốt cùng nhóm có tại [bàn giao phần Trí](../docs/TRI-BAN-GIAO.md). Không đánh dấu các việc đó đã hoàn thành.
- Các mục còn lại ở phần "Giới hạn hiện tại" của `agent/README.md`.
