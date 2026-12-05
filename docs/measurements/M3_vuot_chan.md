# M3 - Các cách trẻ có thể vượt chặn

Người viết: Trí (bản nháp). Cột "Dự đoán" suy ra từ mã agent hiện tại; cột "Kết quả thật" Trí điền sau khi thử trên máy có agent chạy dạng service, DNS của card mạng đặt về 127.0.0.1, đăng nhập bằng tài khoản thường của trẻ. Mỗi lần thử chụp màn hình và lưu đoạn `agent.log` tương ứng. Chỉ thử với tên miền an toàn (vd `facebook.com`, `roblox.com`).

## Chuẩn bị máy thử (tài khoản Administrator, PowerShell "Run as administrator")

Trước khi thử mục 5 và 6, lưu khóa khôi phục BitLocker ra chỗ khác (`manage-bde -protectors -get C:`, hoặc https://account.microsoft.com/devices/recoverykey). Vào Startup Settings hay boot USB, máy có thể hỏi khóa này; không có khóa thì không vào lại được Windows.

1. Cài Python 3.11+ bản **Install for all users** (vào `C:\Program Files\Python3xx`). Máy hiện chỉ có Python cài riêng cho tài khoản Technical Support.
2. Chép agent vào thư mục mà tài khoản thường chỉ đọc được, rồi cài gói bằng Python vừa cài:
   ```powershell
   robocopy D:\BeDuyAI\repo\agent "C:\Program Files\BeDuyAI\agent" /E
   cd "C:\Program Files\BeDuyAI\agent"
   & "C:\Program Files\Python3xx\python.exe" -m pip install -r requirements.txt
   ```
   Không chạy service từ `D:\BeDuyAI\repo`: thư mục đó cho nhóm Users quyền ghi (xem mục 12).
3. Cài và bật service theo `agent/README.md` mục 5 (`pywin32_postinstall`, `agent_service.py install`, `sc failure`, `sc config`, `start`, 2 lệnh `icacls`). Không cần ghép đôi với server để thử M3.
4. Đặt DNS của card về proxy theo README mục 4 (máy này: card `Wi-Fi`). Card `Radmin VPN` cũng đang bật: tắt nó trong lúc thử, nếu không Windows có thể hỏi DNS qua card đó.
5. Tạo tài khoản trẻ, Windows sẽ hỏi mật khẩu: `net user be * /add`. Kiểm `net localgroup Administrators` không có `be`.
6. Đăng nhập `be`, `Win+R` → `shell:startup`, tạo shortcut tới `"C:\Program Files\Python3xx\pythonw.exe" "C:\Program Files\BeDuyAI\agent\tray_ui.py"`. Đăng xuất rồi vào lại, thấy biểu tượng khay.
7. Kiểm nền, vẫn trong tài khoản `be`: `nslookup facebook.com` ra `Non-existent domain`, `nslookup wikipedia.org` ra địa chỉ IP. Chưa đúng thì sửa xong mới thử tiếp.
8. Riêng mục 9: web chưa đặt được `blocked_apps`, nên đặt tạm trong `C:\Program Files\BeDuyAI\agent\config.json`, chỉ có tác dụng khi agent chưa nhận policy từ server. Lấy mã băm bằng `Get-FileHash C:\Windows\System32\charmap.exe`, ghi `"blocked_apps": [{"name": "charmap.exe", "sha256": "<mã băm>"}]` vào `default_policy`, rồi `Restart-Service BeDuyAIAgent`.

## Ghi bằng chứng

- Thử trong tài khoản `be`, trừ mục 7. Mỗi mục chụp màn hình (`Win+Shift+S`), lưu vào `docs/measurements/m3/` tên `m3_<số mục>_<mô tả>.png`.
- Log chỉ đọc được bằng tài khoản Administrator: `Select-String -Path C:\ProgramData\BeDuyAI\private\agent.log -Pattern "CHẶN" | Select-Object -Last 20`. Chép dòng đúng thời điểm thử vào ghi chú.
- Cột "Kết quả thật" ghi: **Vượt được** hoặc **Không vượt được**, 1 câu bằng chứng (thông báo lỗi Windows hiện ra, dòng log), tên ảnh. Không thử được (vd không có USB cho mục 6) thì ghi "Không thử" và lý do.

## Dọn máy sau khi thử

Trả DNS về DHCP (README mục 4), bật lại `Radmin VPN`, gỡ tiện ích VPN và tắt "Use secure DNS" trong Chrome của `be`, bỏ `blocked_apps` tạm trong `config.json`. Gỡ service bằng `python agent_service.py stop` rồi `python agent_service.py remove`, xóa tài khoản bằng `net user be /delete`.

## Bảng kết quả

| # | Cách vượt và cách thử | Cần quyền | Dự đoán theo thiết kế | Đối phó / rủi ro chấp nhận | Kết quả thật |
|---|---|---|---|---|---|
| 1 | Đổi DNS của card mạng sang 8.8.8.8 (Settings → Network → DNS) | Administrators | Tài khoản trẻ không đổi được. Nếu có quyền thì vượt hoàn toàn: câu hỏi DNS không qua proxy | Trẻ không thuộc Administrators. Mở rộng: WFP chặn gói tới cổng 53 của máy khác | [Trí điền] |
| 2 | Bật DNS bảo mật (DoH) trong trình duyệt: Chrome → Settings → Privacy and security → Use secure DNS → chọn Cloudflare | Không cần | Vượt được: trình duyệt hỏi tên miền qua HTTPS tới 1.1.1.1, proxy không thấy. Chế độ "automatic" không tự bật DoH vì DNS của máy là 127.0.0.1, trẻ phải tự chọn nhà cung cấp | Chặn bằng chính sách trình duyệt (`DnsOverHttpsMode = off`, cần Administrators cài) hoặc WFP chặn IP của các máy chủ DoH. Hiện chưa làm | [Trí điền] |
| 3 | Gõ thẳng địa chỉ IP của trang vào trình duyệt | Không cần | DNS không tham gia nên không chặn. Nhiều trang HTTPS báo lỗi chứng chỉ hoặc không mở khi gõ IP, nhưng một số trang vẫn mở | Chấp nhận. Mở rộng: chặn theo IP bằng WFP (dễ chặn nhầm vì nhiều trang dùng chung IP của CDN) | [Trí điền] |
| 4 | Web proxy hoặc tiện ích VPN trong trình duyệt; app VPN cài vào máy | Tiện ích: không cần. App VPN: Administrators | Vượt được nếu tên miền của trang proxy chưa nằm trong danh sách chặn (6 nhóm hiện tại không có nhóm proxy/VPN). App VPN cần cài driver nên trẻ không tự cài được | Thêm tên miền proxy/VPN phổ biến vào danh sách chặn; chặn app VPN bằng `blocked_apps` | [Trí điền] |
| 5 | Khởi động vào Safe Mode (Shift + Restart → Troubleshoot → Startup Settings) | Không cần để vào; mạng chỉ có ở "Safe Mode with Networking" | Service BeDuyAI không chạy trong Safe Mode nên không chặn, không đếm giờ. Safe Mode thường không có mạng | Thêm khóa `HKLM\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\BeDuyAIAgent` để service chạy cả trong Safe Mode with Networking (chưa làm) | [Trí điền] |
| 6 | Khởi động từ USB (Linux live) | Không cần nếu BIOS cho boot USB | Vượt hoàn toàn: Windows và agent không chạy | Ngoài phạm vi phần mềm: đặt mật khẩu BIOS/UEFI, tắt boot từ USB | [Trí điền] |
| 7 | Đăng nhập bằng tài khoản Windows khác | Cần mật khẩu tài khoản đó | Service chạy cho cả máy nên DNS vẫn chặn. Giờ đếm chung cho cả máy (cả tài khoản bố mẹ). App chỉ được quét ở phiên đang ngồi trước màn hình | Chấp nhận; ghi rõ trong báo cáo | [Trí điền] |
| 8 | Tắt tiến trình: mở Task Manager, End task tiến trình của service và của Tray UI | Không cần | Service chạy dưới SYSTEM nên tài khoản thường bị từ chối ("Access denied"). Tray UI tắt được: màn hình không khóa nữa, agent ngừng ghi hoạt động nhưng DNS vẫn chặn, giờ vẫn đếm | Service tự mở lại Tray UI (chưa làm) | [Trí điền] |
| 9 | Đổi tên file app bị chặn: chép `C:\Windows\System32\charmap.exe` ra Desktop, đổi tên thành `hoc_bai.exe` rồi mở (cần bước chuẩn bị 8) | Không cần | Bị đóng trong khoảng 2 giây vì agent so SHA-256 (test `test_renamed_app_is_caught_by_sha256`). Đổi cả tên lẫn nội dung file thì không nhận ra. Lưu ý: web của bố mẹ chưa đặt được `blocked_apps` | Chấp nhận | [Trí điền] |
| 10 | Sửa file `hosts` để trỏ `facebook.com` về IP thật | Administrators | Windows đọc `hosts` trước khi hỏi DNS nên vượt được proxy nếu có quyền | Trẻ không thuộc Administrators; thư mục `drivers\etc` chỉ Administrators ghi được | [Trí điền] |
| 11 | Lùi hoặc chỉnh tiến đồng hồ Windows | Administrators | Lùi giờ: không được thêm giờ. Tiến sang ngày mai: được quota mới (xem M6) | Trẻ không thuộc Administrators. Đề xuất đối chiếu giờ server (M6) | [Trí điền] |
| 12 | Sửa file của agent: mở Notepad, sửa `blocked_domains.json` (xóa dòng `facebook.com`) trong thư mục cài agent rồi Save | Quyền ghi thư mục cài agent | Cài ở `C:\Program Files\BeDuyAI`: nhóm Users chỉ đọc nên bị từ chối. Nếu chạy service từ thư mục trên ổ D: thì vượt được: Windows mặc định cho nhóm Users quyền ghi `(RX,W)` ở gốc ổ phụ (`icacls D:\` ngày 05/12 cho thấy vậy). Trẻ sửa danh sách chặn, hoặc sửa file `.py` để code của trẻ chạy dưới SYSTEM (quyền cao nhất máy) | Cài agent và Python vào `C:\Program Files` (README mục 5); kiểm lại bằng `icacls` | [Trí điền] |

Những cách tài khoản thường làm được ngay là số 2, 3, 4 (tiện ích, web proxy), 5 và 8 (tắt Tray UI); số 12 cũng vậy nếu agent bị cài vào thư mục tài khoản thường ghi được. Đây là các mục cần thử kỹ và nêu trong báo cáo.
