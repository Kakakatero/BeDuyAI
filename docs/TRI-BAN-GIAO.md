# Bàn giao phần Trí ngày 28/12/2026

Người phụ trách: Trí. Nhánh làm việc: `tich-hop`, nền `1311fcf`. Các thay đổi nằm ở commit ngay sau đó, Trí còn cần đọc lại.

## Phần đã chuẩn bị

- Đã viết mục 5.2 và 5.4 của [báo cáo](BaoCao.md), rà lại mô tả service và lưu bộ đếm trong mục 3.3. Mục 4.2 đã có nội dung và dẫn chứng; Hình 3.2, 3.3 còn chờ ảnh thật.
- Đã điền M3, M4.3, M5 trong [phụ lục kỹ thuật mạng](BaoCaoKyThuatMang.md), ghi rõ số đo loopback và các phép chưa thử. M2 và M6 đã có nội dung. M1 do Trình phụ trách.
- Đã cập nhật [M3 chi tiết](measurements/M3_vuot_chan.md) và [README agent](../agent/README.md) theo mã Dashboard hiện tại, bổ sung hạn chế của phép đo khóa máy và phục hồi agent.
- Đã chạy lại bộ test agent: 71 test qua. Lỗi quyền của cache/thư mục tạm cũ được tránh bằng tham số chạy, không đổi ACL. Lệnh, kết quả và đối chiếu số đo nằm trong [biên bản kiểm tra](measurements/kiem-tra-tri-20261228.txt).
- Đã cập nhật [khai báo AI phần Trí](../agent/AI_USAGE.md). Chưa sửa mã nguồn trong đợt hoàn thiện tài liệu này.

## Việc còn cần Trí trực tiếp làm

Các ô dưới đây chưa được đánh dấu hoàn thành. Hướng dẫn cài đặt là công việc cho lần thử trực tiếp, chưa được thực hiện trong đợt này.

| Việc | Cách kiểm tra và bằng chứng cần lưu | Kết quả chờ điền |
|---|---|---|
| Hình 3.2 | Chạy agent và Tray thật, chụp popup có hạn mức, giờ đã dùng, kết nối và lý do chặn. Lưu ảnh trong `docs/measurements/`, chèn vào đúng chỗ ở mục 3.3 | [Chưa chụp] |
| Hình 3.3 | Chụp thông báo khi một ứng dụng thử bị chặn, có tên và lý do; có thể kết hợp phép đổi tên `.exe` | [Chưa chụp] |
| Bản cài Windows Service | Làm theo mục 5 của README agent bằng người quản trị, cài agent/Python ở Program Files. Kiểm tra quyền thư mục chương trình và `private`; dùng tài khoản trẻ riêng không thuộc Administrators | [Chưa cài và nghiệm thu] |
| F1 trên tài khoản trẻ | Thử lịch, hạn mức ngày thường/cuối tuần, nhắc 10/5/1 phút, ân hạn 60 giây, rảnh tay, ngủ/thức và đăng nhập lại lúc bị khóa. Ghi cả trạng thái agent và màn hình khóa thật | [Chưa thử trọn luồng] |
| F2 trên tài khoản trẻ | Thử tên miền con, SafeSearch của Google/YouTube/Bing, chặn app theo tên và SHA-256, thông báo lý do. Với YouTube, kiểm tra trường hợp nhóm video được cho phép để quan sát SafeSearch | [Chưa nghiệm thu trình duyệt và Tray thật] |
| F5 và bảo vệ cục bộ | Kiểm tra trẻ không đọc được token thiết bị/cache riêng, không sửa được file cài agent, không dừng được service, không đổi được DNS/giờ. Kiểm tra riêng ACL của hosts vì máy thử trước cho Users ghi | [Chưa thử bằng tài khoản trẻ] |
| M3 mục 5/6/7 | Thử Safe Mode, USB boot nếu có thiết bị phù hợp, và đăng nhập tài khoản Windows khác theo M3 chi tiết. Ghi rõ trường hợp không thử được và lý do | [Chưa thử] |
| M3 sau cấu hình bảo vệ | Thử lại DoH sau chính sách trình duyệt; thử Tray guard dưới service và trường hợp Tray giả. DoT/VPN thật chưa có bằng chứng. Không suy kết quả từ phép API DoH/CONNECT cũ sang trình duyệt hiện tại | [Chưa thử lại] |
| M4 qua Wi-Fi với Trình | Dùng server thật trên máy Trình qua HTTPS/WSS, CA đúng. Đo chính sách từ Dashboard tới `policy_version` mới; đo lệnh khẩn và thời điểm màn hình khóa. Ghi từng mẫu, mẫu lỗi và điều kiện mạng | [Chưa đo] |
| M5 qua Wi-Fi và SCM | Thử mất mạng thật, máy chủ dừng/chạy lại và agent dừng đột ngột. Đo nối lại, gửi bù/trùng sự kiện, dữ liệu bộ đếm sau sự cố và SCM tự bật lại service | [Chưa đo] |
| Xóa dữ liệu khi agent ngoại tuyến | Cùng Trình tạo sự kiện chờ, xóa từ Dashboard lúc agent ngoại tuyến rồi nối lại; kiểm tra dữ liệu cũ có gửi lên trước lệnh `wipe_data` không | [Chưa thử] |
| Đọc lại trước khi ghép Word | Trí đọc mục 3.3, 4.2, 5.2, 5.4, M2 đến M6 và khai báo AI; đối chiếu hình/số đo sau lần thử trực tiếp | [Chưa xác nhận đã đọc] |

`measure_with_server.py` hiện tự chạy máy chủ cùng máy và dùng loopback. Truyền đường dẫn thư mục server của máy khác vào script này không biến phép đo thành Wi-Fi. Số cũ chỉ dùng cho điều kiện đã ghi. Khi đo lại, cần lưu CSV/TXT mới và mô tả cách bấm giờ; không ghi đè bộ số đo cũ.

## Nội dung cần chốt cùng nhóm

- [ ] Chốt ánh xạ 6 nhóm theo đề giữa agent, server và Dashboard. Repo chưa có tập thử chính thức của đề; danh sách hiện tại có nhóm người lớn mô phỏng, cần ghi đúng phạm vi kiểm chứng F2.
- [ ] Chốt cách xử lý khi mất biểu tượng khay. Hiện service ngừng ghi hoạt động nhưng vẫn chặn/đếm giờ; mục STRIDE 8 ghi đề yêu cầu agent tự dừng. Duy cập nhật phần 4.3 theo quyết định của nhóm.
- [ ] Chốt có ngưỡng số ngày mất kết nối hay giữ luật vô thời hạn, và cách xử lý sự kiện chưa gửi quá thời hạn lưu. Không ghi ngưỡng mới khi chưa thống nhất và chưa hiện thực.
- [ ] Chốt tỉ lệ đóng góp và thông tin thành viên để ghép báo cáo. Trình phụ trách ghép `BaoCao.docx`.

## Ghi chú để Trí trao đổi với Trình và Duy

Đây là ghi chú bàn giao, chưa gửi tin nhắn cho thành viên khác.

- Với Trình: mục 2 ASVS trong `THREATMODEL.md` còn ghi CSRF/rate limit cần bổ sung, TLS/pinning và AES-GCM đang hoàn thiện, trong khi bảng STRIDE và mã hiện tại đã có các phần này. Nhờ Trình cập nhật theo kiểm chứng phía server; giữ riêng việc chưa thử HTTPS/WSS hai máy. Phần `GIAO-TIEP-AGENT.md` mục 9, 10 cũng còn mô tả cũ về WebSocket, TLS, heartbeat và câu hỏi Trí đã trả lời trong README agent.
- Với Trình: M4/M5 cũ gọi API trực tiếp và kết thúc phép khóa ở `state=locked`; không dùng làm bằng chứng màn hình Windows đã khóa hoặc SCM đã tự phục hồi. Cần cùng thử thêm xóa dữ liệu khi agent ngoại tuyến.
- Với Trình: `GIAO-TIEP-AGENT.md` mục 5 ghi khi `policy_version` bằng 0 thì agent giữ luật mặc định trong `config.json`. Bản agent mới nhận theo nội dung server trả, kể cả ở phiên bản 0, và mặc định của agent đã đổi thành 120 phút cho khớp `load_policy`. Nhờ Trình sửa câu này. Đổi mặc định ở server thì đổi cả `agent/config.json`.
- Với Trình: khi agent chưa báo xóa xong, server lọc sự kiện cũ theo `ts` của máy trẻ. Đồng hồ máy trẻ chạy nhanh hơn giờ thật thì sự kiện cũ vẫn được lưu. Cần chốt có xử lý thêm ở server không, ví dụ bỏ sự kiện có `ts` ở tương lai trong lúc lệnh xóa còn chờ.
- Với Duy: bảng 2.1 của báo cáo còn dòng thay miền giả người lớn là chưa làm, trong khi đã thay và đo F2 ngày 28/12; việc còn lại là chốt nhóm và phạm vi tập thử. Duy cập nhật bảng tổng hợp sau demo và phần 4.3 sau khi nhóm chốt hành vi mất Tray.
- Với Duy: `docs/AI_USAGE.md` đang ghi kết quả Codex trước là 64 test và phần báo cáo mới có nháp 3.3/4.2. Đợt này đã chạy đủ 71 test và bổ sung 5.2/5.4, M3/M4.3/M5; chi tiết nằm trong `agent/AI_USAGE.md`. Nhờ Duy cập nhật file khai báo chung khi gom bài.

## Những hạn chế còn giữ trong bản hiện tại

Tray giả chưa được vá. Chưa có WFP, ngân sách theo nhóm ứng dụng hay gỡ cài đặt bằng mật khẩu phụ huynh. Số đo và test tự động hiện có không thay cho các ô thử trực tiếp còn trống ở trên. Các hạn chế này đã đưa vào mục 5.4 để ghép báo cáo.
