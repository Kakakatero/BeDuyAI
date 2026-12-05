# M2 - So sánh các cách chặn web trên máy trẻ

Người viết: Trí (bản nháp, cần đọc lại trước khi đưa vào BaoCaoKyThuatMang).
Số liệu của DNS proxy lấy từ lần đo thật ngày 04/12 (`m4_dns_20261204-125157.txt`, `m4_resources_20261204-130619.txt`). Ba cách còn lại không đo, chỉ đánh giá theo cách hoạt động.

| | File `hosts` | DNS proxy (nhóm chọn) | HTTP(S) proxy | WFP (Windows Filtering Platform) |
|---|---|---|---|---|
| Chặn ở đâu (tầng OSI) | Tầng 7: Windows đọc `C:\Windows\System32\drivers\etc\hosts` trước khi hỏi DNS | Tầng 7: trả lời câu hỏi DNS (gói UDP cổng 53) ngay tại 127.0.0.1 | Tầng 7: mọi request HTTP của trình duyệt đi qua proxy | Tầng 3-4: lọc gói theo địa chỉ IP, cổng, chương trình, ngay trong nhân Windows |
| Chặn theo gì | Đúng tên ghi trong file, không có dấu `*`: phải ghi riêng `www.`, `m.`... | Tên miền và mọi miền con (`a.b.facebook.com` khớp luật `facebook.com`) | HTTP: cả đường dẫn. HTTPS: chỉ thấy tên miền (trong `CONNECT`) nếu không giải mã TLS | IP + cổng; không biết tên miền |
| Với HTTPS | Chặn cả trang | Chặn cả trang; ép SafeSearch bằng bản ghi CNAME | Muốn thấy đường dẫn phải giải mã TLS (tầng 6): cài CA giả lên máy trẻ, khi đó proxy đọc được cả mật khẩu, trang ngân hàng | Không thấy gì bên trong |
| Ghi lại cho báo cáo | Không | Có: log mọi truy vấn, sự kiện `domain_query`, `blocked_domain` | Có, chi tiết nhất (cả đường dẫn) | Chỉ IP |
| Giải thích cho trẻ | Không (trình duyệt báo lỗi) | Có, qua Tray UI (thông báo + "Xem chi tiết") | Có thể trả về 1 trang giải thích (với HTTP) | Không |
| Công làm | Rất ít, nhưng cần quyền Administrators để ghi file | Vừa: `dns_proxy.py` ~330 dòng Python, không cần driver | Lớn: proxy + cài CA + đặt proxy hệ thống | Lớn nhất: viết C/C++ gọi API WFP, cấu hình sai là mất mạng cả máy |
| Trẻ vượt bằng | Gõ thẳng IP, VPN | DoH/DoT trong trình duyệt, gõ thẳng IP, VPN, cache DNS còn từ trước; đổi DNS của card mạng (cần quyền Administrators) | App không dùng proxy hệ thống; tài khoản thường tự tắt được proxy trong Settings; VPN | Khó vượt từ tài khoản thường; nhưng trang đổi IP hoặc dùng chung IP của CDN thì sót hoặc chặn nhầm |
| Hiệu năng | Nhanh nhất (đọc file, không gửi gói tin) | Đo được: chậm thêm p50 1,31 ms, p95 9,16 ms so với hỏi thẳng 8.8.8.8; miền bị chặn trả lời trong 1,91 ms (p50); CPU 0,75% của 1 lõi lúc rảnh, 3,1% lúc ~10 truy vấn/giây; RAM ~39 MB | Chậm nhất: mọi byte của trang đi qua proxy (thêm giải mã và mã hóa lại nếu đọc HTTPS) | Rất nhanh (lọc trong nhân) |

## Vì sao nhóm chọn DNS proxy

1. Đúng yêu cầu đề F2: proxy ở 127.0.0.1:53, chặn cả miền con, ép SafeSearch, và có log truy vấn để làm báo cáo top 10 tên miền.
2. Không phải giải mã HTTPS nên không cài CA giả lên máy trẻ. Agent chỉ biết tên miền, không đọc được nội dung trang.
3. Viết được bằng Python trong thời gian đồ án, không cần driver trong nhân.
4. Mỗi lần hỏi tên miền chỉ chậm thêm khoảng 1 ms (p50).

## Giới hạn (sẽ thử thật ở M3)

- Chỉ chặn được cả trang (cả tên miền), không chặn riêng 1 video hay 1 bài viết, vì đường dẫn nằm trong HTTPS đã mã hóa.
- DoH/DoT, VPN và gõ thẳng IP đều đi vòng qua proxy.
- Trình duyệt chỉ báo "không tìm thấy trang" (NXDOMAIN). Lý do chặn hiện ở Tray UI.

Nếu còn thời gian, có thể dùng thêm WFP để chặn gói DNS (cổng 53) đi thẳng ra ngoài và chặn IP của các máy chủ DoH phổ biến. Khi đó mọi truy vấn DNS buộc phải đi qua proxy.
