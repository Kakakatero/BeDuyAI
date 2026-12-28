# M6 - Đồng hồ và cách đếm giờ khi giờ máy bị đổi

Người viết: Trí (bản nháp, cần đọc lại trước khi đưa vào BaoCaoKyThuatMang).
Mã nguồn: `agent/quota_manager.py`. Việc đếm giờ không gửi gói tin nào. Giờ server lấy từ header `Date` của HTTP response (tầng 7) mà nhịp tim `GET /agent/policy` nhận về mỗi 60 giây.

## Thiết kế

- Agent dùng hai loại đồng hồ:
  - `time.monotonic()` giống đồng hồ bấm giờ: chỉ tăng, và đổi giờ Windows không ảnh hưởng tới nó. Agent dùng nó để đo thời gian trẻ đã dùng.
  - Giờ server (`ServerClock`) dùng để biết hôm nay ngày nào, thứ mấy (chọn quota ngày thường hay cuối tuần) và đang ở ô 30 phút nào của lịch 7×48. Mỗi nhịp tim agent ghi lại giờ server làm mốc, giữa hai nhịp tim thì cộng thêm thời gian monotonic đã trôi qua. Vì vậy đổi giờ Windows không làm đổi ngày của bộ đếm.
  - Giờ Windows chỉ còn dùng khi agent vừa khởi động và chưa nối được server lần nào.
- Mỗi nhịp tim agent so giờ Windows với giờ server. Lệch quá 5 phút (`CLOCK_WARN_SEC`) thì ghi cảnh báo vào log và báo cho trẻ trên Tray UI, một lần cho tới khi giờ đúng lại.
- Ngày tính theo giờ Việt Nam cố định (UTC+7), giống báo cáo của server, không theo múi giờ Windows. Tài khoản thường có quyền đổi múi giờ (`SeTimeZonePrivilege`); nếu theo múi giờ máy thì đặt sang UTC+14 là ngày mới tới sớm 7 tiếng.
- Mỗi giây agent cộng đúng khoảng thời gian monotonic đã trôi qua, tối đa 5 giây một lần (`MAX_STEP`), và không bao giờ cộng số âm. Nhờ giới hạn này, thời gian máy ngủ hay bị treo không bị tính oan.
- Bộ đếm chỉ về 0 khi ngày tiến lên. Lùi giờ về hôm qua không reset bộ đếm. Hạn mức lấy theo thứ của ngày đang đếm, nên lùi từ thứ 2 về Chủ nhật cũng không được hạn mức cuối tuần.
- Bộ đếm được lưu xuống SQLite mỗi 30 giây, và lưu ngay khi bố mẹ khóa hoặc cộng giờ. Khởi động lại máy không được thêm giờ; mất điện đột ngột chỉ mất tối đa 30 giây đếm.
- Agent nhắc khi còn 10, 5 và 1 phút; hết giờ thì ân hạn 60 giây rồi khóa. Các mốc này đều tính bằng monotonic.
- Agent không so mốc monotonic giữa 2 máy, vì mỗi máy có mốc riêng. Server chỉ nhận `ts` (giờ UTC của máy trẻ) trong từng sự kiện.

## Kiểm chứng bằng test tự động

Chạy `cd agent && python -m pytest test_rules.py test_server_clock.py -v` (đều qua ngày 28/12). `test_rules.py` truyền thẳng `now` và `mono` (monotonic) giả vào `tick()`. `test_server_clock.py` cho agent gọi một server HTTP giả gửi header `Date` lệch với giờ máy. Cả hai không cần đổi giờ thật của máy.

| Tình huống | Test | Kết quả |
|---|---|---|
| Trẻ lùi đồng hồ về hôm qua | `test_clock_rollback_does_not_reset_quota` | Vẫn giữ 100 giây đã dùng; sang ngày mới thật mới đếm lại từ 0 |
| Lùi từ thứ 2 về Chủ nhật | `test_clock_rollback_to_weekend_keeps_weekday_limit` | Hạn mức vẫn là 60 phút của thứ 2, không thành 120 phút |
| Giờ Windows nhanh hoặc chậm 1 ngày so với server | `test_quota_day_follows_server_when_windows_clock_is_changed` | Bộ đếm theo ngày của server, trẻ thấy thông báo lệch 1440 phút |
| Đổi múi giờ Windows sang UTC+14 | `test_windows_time_zone_does_not_change_the_day` | Agent vẫn tính theo UTC+7 |
| Lệch 4 phút, rồi 6 phút | `test_warns_once_until_clock_is_right_again` | 4 phút không báo; 6 phút báo đúng 1 lần, giờ đúng lại rồi lệch nữa thì báo lại |
| Header `Date` sai dạng | `test_bad_date_header_is_ignored` | Bỏ qua, agent vẫn đếm bình thường |
| Máy ngủ 1 giờ rồi thức dậy | `test_sleep_does_not_count_as_usage` | Chỉ tính tối đa 5 giây |
| Khởi động lại agent / máy | `test_restart_keeps_used_time` | Giữ nguyên số giây đã dùng |
| Không chạm chuột/phím | `test_idle_time_is_not_counted` | Không tính giây nào |
| Ngoài khung giờ được dùng | `test_outside_schedule_locks_without_counting` | Khóa ngay, không đếm |
| Sắp hết giờ | `test_warnings_at_10_5_1_minutes_then_grace_then_lock` | Nhắc 10/5/1 phút, ân hạn 60 giây rồi khóa |

## Thử trên máy thật (cần tài khoản Administrators để đổi giờ)

Cách nhanh nhất là chạy `python measure_clock.py` trong PowerShell "Run as administrator" (khoảng 1,5 phút). Các bước dưới đây để làm bằng tay khi cần chụp ảnh. Bước 1 đến 10 chạy agent không có server, nên agent dùng giờ Windows và tiến sang ngày mai vẫn được quota mới.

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
8. Tiến sang ngày mai (từ hôm qua cộng 2 ngày): `Set-Date (Get-Date).AddDays(2)`, đợi 5 giây, chạy `Get-Used`. Mong đợi: `used_sec` về gần 0, tức quota mới, vì agent chưa nối server lần nào (mục cuối). Có server thì không về 0.
9. Trả giờ: bật lại **Set time automatically**, bấm **Sync now**, kiểm `Get-Date` đã đúng. Tắt 2 cửa sổ agent và Tray UI (Ctrl+C), xóa dữ liệu tạm: `Remove-Item -Recurse "$env:TEMP\beduyai-m6"`.
10. Chép các dòng `Get-Used` vào mục "Kết quả thử bằng tay" bên dưới, kèm ảnh chụp từng bước (lưu ở `docs/measurements/m6/`).

Agent không ghi log khi đếm giờ, nên bằng chứng là các dòng `Get-Used` (giờ máy lúc đọc + `used_sec`) và ảnh Tray UI.

### Kết quả sau khi có đối chiếu giờ server (chạy tự động ngày 28/12)

Script `agent/measure_clock.py` chạy agent thật với quota mặc định 60 phút, đóng vai Tray UI, và đổi giờ bằng `Set-Date`. Một server giả gửi header `Date` theo giờ thật, đóng vai máy chủ ở máy khác: nếu chạy server thật trên cùng máy thì giờ của server cũng bị đổi theo. Kết quả: `m6_clock_20261228-105544.csv/.txt`.

| Bước | Giờ máy sau khi đổi | `used_sec` trước → sau | Kết luận |
|---|---|---|---|
| Dùng máy 20 giây | 28/12 10:54 (đúng) | 0 → 20 | |
| Lùi 3 giờ, dùng 50 giây | 28/12 07:54 | 20 → 72 | Vẫn đếm tiếp. Nhịp tim ghi cảnh báo lệch -10800 giây |
| Lùi về hôm qua, dùng 10 giây | 27/12 10:55 | 72 → 84 | Không về 0. Hôm qua là Chủ nhật nhưng hạn mức vẫn 60 phút |
| Tiến sang ngày mai | 29/12 10:55 | 85 → 99 | Không về 0, không được quota mới |

Ở bước cuối, giờ máy chỉ ở ngày 29/12 khoảng 3 giây (10:55:36,8 đến 10:55:39,8 theo sự kiện Kernel-General 1 trong nhật ký Windows), rồi dịch vụ Windows Time tự kéo về giờ đúng. Vì vậy cột `clock` của bước này trong file CSV ghi 28/12. Agent kiểm tra ngày mỗi giây nên 3 giây là đủ để bộ đếm bị xóa nếu còn theo giờ Windows.

Trước khi đo, giờ máy nhanh khoảng 12 giây. Sau khi đo, `w32tm /stripchart` cho thấy máy lệch +0,03 giây so với time.windows.com.

Đã thử thêm với server của Trình (bản `main`, không đổi giờ máy): agent đọc được `Date: Mon, 28 Dec 2026 03:52:24 GMT` và tính ra 10:52:24 ngày 28/12.

### Kết quả trước khi có đối chiếu giờ server (chạy tự động ngày 05/12)

Lần này agent không nối server, quota đặt 24 giờ. Kết quả: `m6_clock_20261205-163728.csv/.txt`.

| Bước | Giờ máy | `used_sec` trước → sau | Kết luận |
|---|---|---|---|
| Dùng máy 60 giây | 05/12 16:36 (đúng) | 0 → 63 | |
| Lùi 3 giờ, dùng 30 giây | 05/12 13:36 | 63 → 98 | Vẫn đếm tiếp, không về 0. Đúng thiết kế |
| Lùi về hôm qua, dùng 10 giây | 04/12 16:37 | 98 → 111 | Không về 0, trẻ không được thêm giờ. Đúng thiết kế |
| Tiến sang ngày mai, dùng 10 giây | 06/12 16:37 | 112 → 13 | Về 0 rồi đếm lại: được quota mới. Đã sửa ngày 28/12 |

Sau khi thử, giờ máy lệch -0,7 giây so với giờ thật script tính được. `w32tm` đồng bộ lại với time.windows.com lúc 16:37:28; kiểm bằng `w32tm /stripchart` thì máy lệch +0,69 giây.

Ngày 05/12 là thứ 7 và quota là 24 giờ, nên lần đo này không thấy lỗi lùi về cuối tuần: lùi từ thứ 2 về Chủ nhật thì hạn mức tăng từ 60 lên 120 phút. Lỗi được tìm ra khi rà lại code ngày 28/12.

## Giới hạn, chưa làm

- Khởi động máy khi không có mạng thì agent chưa có giờ server và phải dùng giờ Windows. Lúc đó chỉnh sang ngày mai vẫn được quota mới, và lịch 7×48 cũng theo giờ đã chỉnh. Khi nối lại được server, giờ đúng ngay nhưng bộ đếm đã về 0 không lấy lại được. Đổi giờ Windows cần quyền Administrators; đổi giờ trong BIOS thì không cần, nên phải đặt mật khẩu BIOS.
- Header `Date` không nằm trong phần có chữ ký HMAC. Chạy `http://` thì máy khác trong mạng LAN có thể sửa giờ này; chạy `https://` thì không.
- Cảnh báo lệch giờ chỉ ghi ở log của agent và báo cho trẻ, chưa gửi lên web cho bố mẹ.
- `ts` của sự kiện lấy theo giờ máy trẻ, nên đổi giờ thì báo cáo theo ngày bị lệch.
- Lúc màn hình đang khóa, 5 phút đầu vẫn bị tính giờ, vì agent chỉ dựa vào thời gian không chạm máy.
- Sai số đếm giờ theo đề F1 (±30 giây/giờ): đã đo ngày 04/12 bằng `agent/measure_quota_accuracy.py`, chạy agent thật 60 phút. Agent đếm 3602 giây so với 3602,1 giây thật, lệch -0,1 giây/giờ, đạt. Trong 61 lần đọc, độ lệch luôn nằm trong khoảng -0,9 đến +0,7 giây (do `used_sec` là số nguyên). Kết quả: `f1_quota_20261204-152945.csv/.txt`.
- Agent chỉ hụt giờ khi một lần tick trễ quá 5 giây (máy quá tải) hoặc máy ngủ. Lần đo trước đó (`f1_quota_20261204-203644`) bị máy ngủ 6 phút 40 giây giữa chừng nên agent đếm thiếu 392 giây. Lần đó không dùng làm số liệu F1, nhưng nó cho thấy agent không tính thời gian máy ngủ.
