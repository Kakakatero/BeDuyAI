# Nhật ký sử dụng AI - phần của Trình

- **Công cụ:** Claude (Anthropic), dùng qua ứng dụng Claude trên máy Mac.
- **Phần việc:** máy chủ, bản đầu của giao diện web, bảo mật, tích hợp, nháp báo cáo.
- **Cách lập nhật ký:** phần 1 dựa vào lịch sử commit. Phần 2 dựa vào các cuộc trò chuyện với AI; câu trong ngoặc kép là tin nhắn nguyên văn của Trình.
- Bản khai tổng hợp: `server/AI_USAGE.md`.

## 1. Từ 11/11 đến 05/12: xây máy chủ

Ở các việc có test, AI viết test cùng với code, nằm trong cùng commit.

| Ngày | Nhờ AI việc gì | AI đã làm | Có test | Commit |
|---|---|---|---|---|
| 11/11 | Dựng khung máy chủ | API đăng nhập, nhận sự kiện, kiểm tra quyền sở hữu thiết bị | Có | `f2b0c19` |
| 11/11 | Lưu quy tắc thật, ghi nhật ký | Phiên bản quy tắc tăng dần, bảng nhật ký kiểm toán | Có | `7c3ec2b`, `0e2c462` |
| 12/11 | Tài liệu cho Trí nối agent | Tài liệu giao tiếp agent, README, sơ đồ kiến trúc | Không | `23bb15d`, `f1969fc` |
| 17/11 | Ký quy tắc để agent phát hiện bị sửa | `GET /agent/policy` có chữ ký HMAC | Có | `fb0190a` |
| 17/11 | Chỉnh màu các trang của bố mẹ | Đổi sang tông dịu | Không | `3c9a005` |
| 22/11 | Ghép đôi máy của con | Mã 8 ký tự hạn 10 phút, dùng một lần; access token và refresh token | Có | `34df937`, `31e71b3`, `adfb738`, `19b65fa` |
| 22/11 | Nhận sự kiện và biết máy còn trực tuyến | Nhận theo lô, chống trùng; nhịp tim | Có | `eaf67f1`, `8d269c6` |
| 22/11 | Cập nhật tài liệu theo code mới | Viết lại tài liệu giao tiếp, thêm sơ đồ kết nối | Không | `29080cf`, `7fa2e1a` |
| 03/12 | Gửi lệnh khẩn tới máy con | WebSocket, ký lệnh, gửi bù khi nối lại; script giả lập agent | Có | `4af70e9`, `46bc808` |
| 03/12 | Bảo mật đăng nhập | Mật khẩu từ 10 ký tự, khóa 15 phút sau 5 lần sai, chống CSRF | Có | `4f5bbaa`, `cb79097` |
| 03/12 | Báo cáo và xóa dữ liệu | Báo cáo ngày/tuần, xuất CSV; tự xóa sau 90 ngày; lệnh xóa ở máy con | Có | `7d09347`, `da1c5dd` |
| 03/12 | Chạy https | TLS với chứng chỉ do nhóm tự ký | Không | `08ea209` |
| 04/12 | Xử lý sự kiện cũ gửi lên sau khi đã xóa; công cụ đo độ trễ | Bỏ sự kiện cũ khi agent chưa xác nhận xóa; script đo và script làm lại chứng chỉ | Có, trừ script | `4d28181`, `4fb329e` |
| 05/12 | Tài khoản cho con, dữ liệu mẫu | Vai trò trẻ chỉ xem; script tạo dữ liệu demo; README | Có | `0f2b5ce`, `959986a`, `05c68b4` |

## 2. Từ 23/12 đến 28/12: tích hợp, chạy thật, viết báo cáo

| Ngày | Trình yêu cầu hoặc phản hồi | AI đã làm | Kiểm lại và kết quả |
|---|---|---|---|
| 23/12 | Gộp phần của ba người, sắp thư mục theo đề, nối web với lệnh thật: "xong trong tối nay chứ k chia ra mai mốt cơ" | Soạn bản vá cho máy chủ, web, thêm mã hóa nhật ký và 5 kịch bản tích hợp | Trình áp bản vá và chạy `pytest` trên máy Mac: 101 test đạt. Commit `fb668c1` |
| 23/12 | Gửi ảnh chụp, góp ý về menu phải cuộn, trang nhật ký lệch, chữ, từ kỹ thuật: "chưa tối ưu, nhìn kì z, lọt thỏm luôn", "màu bị chói, kì quá" | Sửa bố cục, cỡ chữ, màu, thay từ kỹ thuật | Trình xem lại trên trình duyệt rồi mới commit |
| 26/12 | Cài agent trên máy Windows trống: "gì đỏ lè z" (lỗi `pip`) | Tìm ra nguyên nhân: chú thích tiếng Việt trong `requirements.txt` bị đọc sai bảng mã. Khai báo UTF-8 | Trình cài tiếp được, 61 test của agent đạt. Commit `c2e013e` |
| 26/12 | Web báo "chữ ký HMAC sai" khi bấm khóa máy | Hướng dẫn so mã băm của khóa ở hai máy, không cần gửi khóa cho AI | "ồ 2 mã khác nhau". Trình dán lại khóa, lệnh khóa chạy: "ngon lành" |
| 26/12 | "ê mà code lại cái agent cho giống theme của dashboard đi xấu quá" | Làm lại cửa sổ popup của agent | Commit `c2e013e` |
| 26/12 | Bỏ chặn rồi chặn lại một trang mà không có tác dụng: "cache hả ta" | Xác nhận do cache DNS. Agent xóa cache khi quy tắc đổi, giới hạn TTL 30 giây, thêm 3 test | Commit `ed97ba7`. Còn hạn chế: trang đang mở phải đóng trình duyệt |
| 26/12 | "Tui cần bạn làm sườn báo cáo và chia phần viết, làm bám theo requirement của đề" | Soạn sườn báo cáo, bảng yêu cầu và phần chia việc | Trình yêu cầu chia lại, thêm phần cho Duy |
| 27/12 | "còn hôm nay ráng viết cho xong trước những phần có sẵn" | Viết nháp mục 2.3, 3.1, 3.2, 4.1 và vẽ 3 hình | AI đối chiếu nháp với code và sửa một chỗ nói về kiểm chữ ký. Sửa về phần mã hoá cho khớp với yêu cầu đề bài |
| 28/12 | "Kiểm lại repo, mới có cập nhật" | Đối chiếu tài liệu của Duy với code, sửa thời hạn lưu dữ liệu, bổ sung bảng còn thiếu, sửa số test | Trình gộp nhánh và push. Commit `159adb4` |
| 28/12 | "Kiểm tra lại repo, Trí mới sửa" | Soát thay đổi của Trí. Theo ghi chú trong bảng STRIDE, thêm địa chỉ IP cho mọi mục nhật ký và viết một test | 102/102 pytest passed |
| 28/12 | Hoàn thiện khai báo AI và nhật ký này | Soạn `server/AI_USAGE.md` và file này | Đọc qua các đoạn hội thoại được ghi nhận, kiểm tra các đầu việc |
| 28/12 | Đo M1, M4, M5 trên hai máy: "chỉ tui làm từng bước" | Đưa lệnh cho từng bước, đọc ảnh Wireshark, nhật ký agent và số đo Trình gửi | Có đủ ảnh M1, ba sự cố của M5 và 30 mẫu lệnh khẩn qua Wi-Fi. 102 test máy chủ và 119 test agent đạt |
| 28/12 | "Từ phần đã có của Duy, dàn lên template này" | Dàn `BaoCao.docx` theo mẫu, chèn hình và số đo, soạn nháp mục 5.1, 5.3 và cập nhật phụ lục M1, M3, M4, M5 | Các thành viên đọc lại trước khi nộp |
| 29/12 | "Ủa sao có mấy cái nên có chưa xong vậy, làm cho xong hết đi" | Viết giờ theo nhóm ứng dụng, gỡ cài đặt bằng mật khẩu phụ huynh, xếp 6 nhóm phân loại theo đề, kèm test | Trình cài lên Windows và thử từng phần. 107 test máy chủ và 136 test agent đạt |
| 29/12 | Thấy số trong cửa sổ của con đứng yên: "sao 0/3 nãy h, đã dùng cũng đứng luôn" | Sửa cho cửa sổ tự cập nhật khi đang mở; service bỏ qua Tray UI của tài khoản không ngồi trước máy | Trình chạy lại, số nhảy đúng |
| 29/12 | "sao nó hiện còn 10phut mà chưa có tbao ta", rồi yêu cầu thêm ghi chú để khỏi hiểu nhầm | Giải thích số phút đã bỏ phần giây, thêm dòng ghi chú vào cửa sổ của con | Commit `1a8e18c` |
| 29/12 | Đo tiếp trên hai máy | Đưa lệnh từng bước, đọc ảnh và số đo Trình gửi | 30 mẫu quy tắc mới, khóa màn hình thật, ba lần nhắc giờ, tài khoản trẻ, xóa dữ liệu hai bên |
| 29/12 | "viết lại nội dung bài báo cáo cho khoa học, gọn, đủ nội dung" | Viết lại lời văn cả sáu chương của `BaoCao.docx`, thống nhất từ ngữ trong bài và sơ đồ | Số đo và hình đối chiếu với bản trước; Trình đọc lại, chốt phân công và tỉ lệ đóng góp |
| 29/12 | "Trừ trang bìa, giãn dòng 1.5", bảng viền đen, "ráng bóp về nữa đi" | Chỉnh định dạng `BaoCao.docx`, rút câu chữ và thu hình để về giới hạn 30 trang, chuyển hạn chế của từng chức năng về mục tương ứng | Trình mở bằng Word, báo số trang và chỗ bị tràn để sửa tiếp |
| 29/12 | Bộ hình và kịch bản cho video demo, backdrop trình chiếu | Dựng bảng màu, khung hình intro, backdrop, kịch bản dựng và lời đọc | Trình chỉnh nội dung backdrop; nhóm tự quay |

## 3. Bài học rút ra điều gì

Với đồ án này, AI đã giúp nhóm trong việc liệt kê các đầu việc cần triển khai từ prototype của Giảng viên bộ môn. Đồng thời, AI hỗ trợ trong xây dựng kiến trúc tổng quan từ yêu cầu của đề bài, lập bộ test để kiểm thử và hoàn thiện các chức năng. Nhóm đã đóng vai trò ra yêu cầu và định hướng, kiểm lỗi khi có vấn đề lúc chạy thử và làm rõ các vấn đề mới mà AI đã triển khai.
