# M4, M5 đo trên hai máy, ngày 28/12/2026

Người đo: Trình. Mã nguồn: nhánh `tich-hop`, bản `821531f`.

- **Máy chủ:** máy Mac, chạy uvicorn với HTTPS ở cổng 8443, chứng chỉ do CA của nhóm ký.
- **Máy con:** Windows 10 Pro (19045), agent thật, DNS của card mạng trỏ về `127.0.0.1`.
- Hai máy nối cùng Wi-Fi. Buổi trưa là mạng phát từ điện thoại (`172.20.10.x`), buổi tối là Wi-Fi ở nhà (`192.168.1.x`).

## 1. M4: lệnh khẩn (tối, 23:22)

`scripts/do_do_tre.py` gửi 30 lệnh `add_time`, cách nhau 3 giây. Độ trễ tính từ lúc máy chủ ghi lệnh tới lúc agent báo `applied`, cả hai mốc theo đồng hồ máy chủ.

| Thành công | p50 | p95 | Nhỏ nhất | Lớn nhất |
|---|---:|---:|---:|---:|
| 30/30 | 134,6 ms | 286,2 ms | 29,6 ms | 2311,8 ms |

Mẫu số 10 mất 2311,8 ms, chưa rõ nguyên nhân, vẫn tính vào kết quả. Cách tính này khác số đo ngày 04/12 của Trí (1,06 giây): số đó tính tới lúc trạng thái máy đổi, mà agent mỗi giây mới cập nhật trạng thái một lần. Số từng mẫu: `m4_lenh_khan_wifi_20261228.csv`.

## 2. M5: ba sự cố (trưa, agent chạy ở cửa sổ console)

| Giờ | Việc xảy ra |
|---|---|
| 11:47:12 | Tắt Wi-Fi trên máy con. WebSocket đứt |
| 11:47:29 | Agent báo không nối được máy chủ (WinError 10051), chuyển sang quy tắc đã lưu |
| 11:47:34 | Vẫn chặn `instagram.com`. Con bấm xin thêm giờ |
| 11:51:32 | Có lại đường mạng tới máy Mac (lúc bật Wi-Fi, Windows nối nhầm mạng khác nên mất thêm thời gian) |
| 11:51:39 | Agent nối lại máy chủ, gửi bù 14 sự kiện |
| 11:51:50 | Tắt Wi-Fi lần hai |
| 11:54:23 | Bật Wi-Fi |
| 11:54:40 | Agent nối lại, gửi bù 3 sự kiện |
| 11:55:50 | Mạng chập chờn ngoài ý muốn, agent báo hết thời gian chờ; 11:56:50 tự nối lại |
| 12:02:32 | Tắt máy chủ. Agent vẫn chặn `instagram.com` tới 12:05:04. Con bấm xin thêm giờ lúc 12:03 |
| 12:05:13 | Bật lại máy chủ |
| 12:05:59 | Agent nối lại, gửi bù 11 sự kiện |
| 12:10:54 | Tắt ngang agent bằng `Stop-Process -Force`. `nslookup wikipedia.org` báo `No response from server` |
| 12:11:43 | Bật lại agent bằng tay; nối máy chủ sau 0,16 giây, gửi 4 sự kiện nằm chờ |

Hai yêu cầu xin giờ lúc 11:47 và 12:03 đều lên web, mỗi yêu cầu đúng một lần. Bộ đếm `used_sec` ở các nhịp tim quanh lúc tắt agent: 2407, 2466, 2515, 2574, 2634. Ước tính hụt khoảng 4 giây.

## 3. M5: Windows tự bật lại service (tối)

Cài agent vào `C:\Program Files\BeDuyAI\agent` và chạy bằng Windows Service. Tắt tiến trình 5748 lúc 23:38:32. Windows bật tiến trình mới 4016 sau 5,7 giây; agent nối lại máy chủ lúc 23:38:38. Đo một lần.

`icacls` cho thấy Users chỉ có quyền đọc ở thư mục chương trình và `C:\ProgramData\BeDuyAI`, và không có quyền nào ở `private`.

## 4. Chặn ứng dụng đổi tên (tối)

Khai `ping.exe` kèm SHA-256, chép thành `game.exe` rồi chạy. Agent đóng sau 1,4, 1,0 và 1,1 giây.

## 5. Ngày 29/12: đo tiếp trên cùng hai máy

Mã nguồn: nhánh `tich-hop`, bản `d3fd2d3`. Lệch đồng hồ đo bằng `sntp` và `w32tm`: Mac +0,029 giây, Windows -0,572 giây (Windows chạy nhanh hơn).

**Quy tắc mới qua Wi-Fi.** 30/30 mẫu, p50 33,01 giây, p95 50,30 giây, nhỏ nhất 2,89, lớn nhất 52,80. Số từng mẫu: `m4_quy_tac_wifi_20261229.csv`.

**Màn hình khóa thật.** Mốc cuối là lúc tiến trình `LogonUI` xuất hiện, đọc theo đồng hồ Windows. Mỗi phép một lần.

| Phép thử | Mốc đầu | Màn hình khóa (giờ Windows) | Sau khi trừ lệch đồng hồ |
|---|---|---|---|
| Khóa ngay từ web | 08:41:25.590 (máy chủ) | 08:41:28.924 | khoảng 2,7 giây |
| Hết ô lịch | 10:00:00 | 10:00:04.012 | khoảng 3,4 giây |

**Hết hạn mức ngày.** Agent ghi: 10:08:19 nhắc còn 599 giây, 10:13:20 còn 299 giây, 10:17:20 còn 59 giây, 10:19:20 khóa. Từ lúc hết giờ tới lúc khóa khoảng 61 giây.

**Giờ theo nhóm ứng dụng.** Đặt Trò chơi 3 phút, Học tập không giới hạn. Agent nhắc lúc còn 178 và 59 giây, đóng trò chơi khi đếm tới 181 giây; mở lại thì bị đóng sau 0,9 giây. Word vẫn chạy, có bộ đếm riêng.

**Tài khoản trẻ `be-an` (Standard User).** `agent/thu_tai_khoan_tre.ps1` thử mười cách phá: dừng service, xóa service, tắt tiến trình, sửa file chương trình, sửa danh sách chặn, tạo file mới, đọc token, sửa `hosts`, đổi DNS, đổi giờ. Cả mười bị từ chối. `instagram.com` vẫn bị chặn. Tắt Tray UI thì service mở lại sau 16 giây.

**SafeSearch và DoH.** `nslookup` trả `forcesafesearch.google.com` cho Google, `strict.bing.com` cho Bing. Trong Chrome, trang `google.com/safesearch` báo bộ lọc đang bật và bị khóa. Bật DNS bảo mật của Cloudflare trong Chrome thì agent chặn `chrome.cloudflare-dns.com` và Instagram không mở được.

**Xóa dữ liệu từ web.**

| | Máy chủ | Máy trẻ: sự kiện | Máy trẻ: dòng DNS |
|---|---:|---:|---:|
| Trước khi xóa | 762 | 762 | 5579 |
| Sau khi xóa | 0 | 11 | 0 |

11 sự kiện còn lại cùng ghi lúc 10:27:45, không còn dòng cũ nào.

## 6. Chưa đo

- Gỡ cài đặt bằng mật khẩu phụ huynh trên máy thật (mới qua kiểm thử tự động).
- Safe Mode, USB boot, DoT và VPN thật.
