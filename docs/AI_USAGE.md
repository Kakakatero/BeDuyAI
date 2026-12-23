# Khai báo sử dụng công cụ AI — BeDuyAI

Tài liệu này ghi nhận việc sử dụng các công cụ AI hỗ trợ trong quá trình thực hiện đồ án (theo yêu cầu trang 9 của đề bài).

| Hạng mục / Phần việc | Công cụ AI đã sử dụng | Mục đích hỗ trợ | Cách nhóm đã kiểm chứng lại |
|---|---|---|---|
| **Backend & API (`main.py`, `test_basic.py`)** | *[Nhóm điền: ví dụ GitHub Copilot / ChatGPT / Antigravity...]* | Gợi ý cấu trúc endpoint FastAPI, câu lệnh SQL chống race condition (`UPDATE ... used = 1`, `INSERT OR IGNORE`), viết bộ unit/integration test. | Chạy kiểm thử tự động `pytest -v` (45 test pass) và kiểm thử thực tế bằng `curl` / Swagger `/docs`. |
| **Giao diện Web (`dist/`)** | *[Nhóm điền]* | Hỗ trợ bố cục HTML/CSS responsive, xử lý `fetch()` API và vẽ biểu đồ báo cáo trên Dashboard. | Mở trình duyệt kiểm tra từng luồng đăng nhập, sửa policy, xem sự kiện, kiểm tra phản hồi lỗi `401/403/409/422`. |
| **Agent Windows (`agent/`)** | *[Nhóm điền]* | Hỗ trợ cấu trúc DNS Proxy (`socket` UDP), đo hiệu năng M4 (`measure_dns.py`, `measure_resources.py`) và xử lý hàng đợi ngoại tuyến. | Chạy script đo thực tế trên Windows 11, kiểm tra `nslookup` và lưu log CSV/TXT trong `docs/measurements/`. |
| **Tài liệu & Báo cáo (`docs/`)** | Antigravity | Hỗ trợ tổng hợp khung sườn báo cáo, lập bảng `PRIVACY.md`, `THREATMODEL.md`, đối chiếu lý thuyết Mạng máy tính với mã nguồn. | Thành viên nhóm đọc duyệt, đối chiếu lại đúng với code thực tế trong repo và bổ sung ảnh chụp/minh chứng thật. |
