# M6 - Đồng hồ và cách đếm giờ khi giờ máy bị đổi

Người viết: Trí (bản nháp, cần đọc lại trước khi đưa vào BaoCaoKyThuatMang).
Mã nguồn: `agent/quota_manager.py`. Phần này không gửi gói tin nào; kết quả đếm giờ thành sự kiện rồi mới được gửi lên server bằng HTTP.

## Thiết kế

- Agent dùng hai loại đồng hồ:
  - `time.monotonic()` giống đồng hồ bấm giờ: chỉ tăng, và đổi giờ Windows không ảnh hưởng tới nó. Agent dùng nó để đo thời gian trẻ đã dùng.
  - Giờ hệ thống (`datetime.now()`) chỉ dùng để biết hôm nay ngày nào, thứ mấy (chọn quota ngày thường hay cuối tuần) và đang ở ô 30 phút nào của lịch 7×48.
- Mỗi giây agent cộng đúng khoảng thời gian monotonic đã trôi qua, tối đa 5 giây một lần (`MAX_STEP`), và không bao giờ cộng số âm. Nhờ giới hạn này, thời gian máy ngủ hay bị treo không bị tính oan.
- Bộ đếm chỉ về 0 khi ngày tiến lên. Lùi giờ về hôm qua không reset bộ đếm, nên trẻ không được thêm giờ.
- Bộ đếm được lưu xuống SQLite mỗi 30 giây, và lưu ngay khi bố mẹ khóa hoặc cộng giờ. Khởi động lại máy không được thêm giờ; mất điện đột ngột chỉ mất tối đa 30 giây đếm.
- Agent nhắc khi còn 10, 5 và 1 phút; hết giờ thì ân hạn 60 giây rồi khóa. Các mốc này đều tính bằng monotonic.
- Agent không so mốc monotonic giữa 2 máy, vì mỗi máy có mốc riêng. Server chỉ nhận `ts` (giờ UTC của máy trẻ) trong từng sự kiện.

## Kiểm chứng bằng test tự động

Chạy `cd agent && python -m pytest test_rules.py -v` (đều qua ngày 04/12). Test truyền thẳng `now` (giờ hệ thống) và `mono` (monotonic) giả vào `tick()`, nên không cần đổi giờ thật của máy.

| Tình huống | Test | Kết quả |
|---|---|---|
| Trẻ lùi đồng hồ về hôm qua | `test_clock_rollback_does_not_reset_quota` | Vẫn giữ 100 giây đã dùng; sang ngày mới thật mới đếm lại từ 0 |
| Máy ngủ 1 giờ rồi thức dậy | `test_sleep_does_not_count_as_usage` | Chỉ tính tối đa 5 giây |
| Khởi động lại agent / máy | `test_restart_keeps_used_time` | Giữ nguyên số giây đã dùng |
| Không chạm chuột/phím | `test_idle_time_is_not_counted` | Không tính giây nào |
| Ngoài khung giờ được dùng | `test_outside_schedule_locks_without_counting` | Khóa ngay, không đếm |
| Sắp hết giờ | `test_warnings_at_10_5_1_minutes_then_grace_then_lock` | Nhắc 10/5/1 phút, ân hạn 60 giây rồi khóa |

## Thử bằng tay trên máy thật (cần tài khoản Administrators để đổi giờ)

Tài khoản Technical Support thuộc nhóm Administrators nên làm được. Thử với thư mục dữ liệu tạm để bộ đếm thật không bị lệch. Đổi giờ xong phải trả giờ lại ngay: lệch ngày lâu thì các ứng dụng dùng HTTPS (trình duyệt, Claude, Git) có thể báo lỗi chứng chỉ. Không thử lúc đang chạy script đo khác.

1. Cửa sổ 1, PowerShell "Run as administrator", chạy agent:
   ```powershell
   cd D:\BeDuyAI\repo\agent
   $env:BEDUYAI_DATA_DIR = "$env:TEMP\beduyai-m6"
   ..\.venv\Scripts\python agent_service.py console
   ```
   Agent sẽ báo `Máy chưa ghép đôi` và `WebSocket không kết nối được`. Hai dòng này là bình thường, vì thử M6 không cần server.
2. Cửa sổ 2, PowerShell thường, chạy Tray UI (cùng thư mục dữ liệu tạm):
   ```powershell
   cd D:\BeDuyAI\repo\agent
   $env:BEDUYAI_DATA_DIR = "$env:TEMP\beduyai-m6"
   ..\.venv\Scripts\python tray_ui.py
   ```
3. Cửa sổ 3, PowerShell "Run as administrator", tạo lệnh đọc bộ đếm của agent (HTTP tới API nội bộ 127.0.0.1:47800):
   ```powershell
   $env:BEDUYAI_DATA_DIR = "$env:TEMP\beduyai-m6"
   function Get-Used { $t = Get-Content "$env:BEDUYAI_DATA_DIR\local_token"; $s = Invoke-RestMethod "http://127.0.0.1:47800/status?idle=0" -Headers @{"X-Agent-Token" = $t}; "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  used_sec=$($s.used_sec)  state=$($s.state)" }
   ```
4. Settings → Time & language → Date & time → tắt **Set time automatically**. Không tắt thì Windows tự kéo giờ về đúng.
5. Dùng máy khoảng 2 phút (di chuột, gõ phím), chạy `Get-Used`, ghi lại số `used_sec` (gọi là A). Chụp popup Tray UI.
6. Lùi 3 tiếng: `Set-Date (Get-Date).AddHours(-3)`, đợi 30 giây, chạy `Get-Used`. Mong đợi: `used_sec` khoảng A + 30, không về 0.
7. Lùi về hôm qua: `Set-Date (Get-Date).AddDays(-1)`, chạy `Get-Used`. Mong đợi: vẫn không về 0, trẻ không được thêm giờ.
8. Tiến sang ngày mai (từ hôm qua cộng 2 ngày): `Set-Date (Get-Date).AddDays(2)`, đợi 5 giây, chạy `Get-Used`. Mong đợi: `used_sec` về gần 0, tức quota mới. Đây là giới hạn đã biết (mục cuối).
9. Trả giờ: bật lại **Set time automatically**, bấm **Sync now**, kiểm `Get-Date` đã đúng. Tắt 2 cửa sổ agent và Tray UI (Ctrl+C), xóa dữ liệu tạm: `Remove-Item -Recurse "$env:TEMP\beduyai-m6"`.
10. Chép các dòng `Get-Used` vào mục "Kết quả thử bằng tay" bên dưới, kèm ảnh chụp từng bước (lưu ở `docs/measurements/m6/`).

Agent không ghi log khi đếm giờ, nên bằng chứng là các dòng `Get-Used` (giờ máy lúc đọc + `used_sec`) và ảnh Tray UI.

### Kết quả (chạy tự động ngày 05/12)

Các bước 5–9 đã gộp thành script `agent/measure_clock.py`, chạy trong PowerShell "Run as administrator". Script đóng vai Tray UI, đổi giờ bằng `Set-Date`, và cuối cùng (kể cả khi lỗi) tự trả giờ máy về đúng. Kết quả: `m6_clock_20261205-163728.csv/.txt`.

| Bước | Giờ máy | `used_sec` trước → sau | Kết luận |
|---|---|---|---|
| Dùng máy 60 giây | 05/12 16:36 (đúng) | 0 → 63 | |
| Lùi 3 giờ, dùng 30 giây | 05/12 13:36 | 63 → 98 | Vẫn đếm tiếp, không về 0. Đúng thiết kế |
| Lùi về hôm qua, dùng 10 giây | 04/12 16:37 | 98 → 111 | Không về 0, trẻ không được thêm giờ. Đúng thiết kế |
| Tiến sang ngày mai, dùng 10 giây | 06/12 16:37 | 112 → 13 | Về 0 rồi đếm lại: được quota mới. Đây là giới hạn đã biết (mục dưới) |

Sau khi thử, giờ máy lệch -0,7 giây so với giờ thật script tính được. `w32tm` đồng bộ lại với time.windows.com lúc 16:37:28; kiểm bằng `w32tm /stripchart` thì máy lệch +0,69 giây.

## Giới hạn, chưa làm

- Chỉnh giờ tiến sang ngày mai thì được quota mới. Lịch 7×48 cũng theo giờ máy, nên đổi giờ sang ô "được dùng" là mở khóa. Cả hai việc đều cần quyền Administrators, mà tài khoản thường của trẻ không đổi được giờ Windows.
- Chưa đối chiếu giờ server. Đề xuất: mỗi heartbeat đọc header `Date` trong response HTTP (server luôn gửi kèm); lệch quá 5 phút thì lấy ngày theo giờ server cho quota và lịch, rồi ghi cảnh báo vào log.
- `ts` của sự kiện lấy theo giờ máy trẻ, nên đổi giờ thì báo cáo theo ngày bị lệch.
- Lúc màn hình đang khóa, 5 phút đầu vẫn bị tính giờ, vì agent chỉ dựa vào thời gian không chạm máy.
- Sai số đếm giờ theo đề F1 (±30 giây/giờ): đã đo ngày 04/12 bằng `agent/measure_quota_accuracy.py`, chạy agent thật 60 phút. Agent đếm 3602 giây so với 3602,1 giây thật, lệch -0,1 giây/giờ, đạt. Trong 61 lần đọc, độ lệch luôn nằm trong khoảng -0,9 đến +0,7 giây (do `used_sec` là số nguyên). Kết quả: `f1_quota_20261204-152945.csv/.txt`.
- Agent chỉ hụt giờ khi một lần tick trễ quá 5 giây (máy quá tải) hoặc máy ngủ. Lần đo trước đó (`f1_quota_20261204-203644`) bị máy ngủ 6 phút 40 giây giữa chừng nên agent đếm thiếu 392 giây. Lần đó không dùng làm số liệu F1, nhưng nó cho thấy agent không tính thời gian máy ngủ.
