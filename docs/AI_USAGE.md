# Khai báo sử dụng công cụ AI — BeDuyAI

Tài liệu này ghi nhận việc sử dụng các công cụ AI hỗ trợ trong quá trình thực hiện đồ án (theo yêu cầu của đề bài).

| Thành viên / Phần việc | Công cụ AI đã sử dụng | Mục đích hỗ trợ | Cách đã kiểm chứng lại |
|---|---|---|---|
| **Backend & API (`server/main.py`, `tests/test_server.py`, `tests/test_tich_hop.py`)** | *[Trình bổ sung công cụ/model cụ thể]* | Gợi ý cấu trúc FastAPI, xác thực Argon2id, chống CSRF, mã hóa nhật ký AES-GCM, WebSocket lệnh khẩn, viết bộ kiểm thử tự động. | Chạy kiểm thử tự động `pytest` (101 test: 96 test máy chủ và 5 kịch bản tích hợp) và chạy thử trực tiếp qua HTTPS/WSS. |
| **Giao diện Web (`dashboard/`)** | Antigravity | Hỗ trợ nối REST API (`fetch`), xử lý lỗi HTTP (`401/403/409/422`/mất mạng), tích hợp ghép đôi 8 ký tự, hiển thị báo cáo từ dữ liệu thật và rà soát tài liệu. | Chạy `node --check dashboard/app.js`, đối chiếu các luồng đăng nhập, sửa chính sách, gửi yêu cầu, báo cáo trên trình duyệt và kiểm thử API. |
| **Agent Windows (`agent/`)** | Claude Code (Anthropic, Claude Opus 5.5) — chi tiết tại [`agent/AI_USAGE.md`](../agent/AI_USAGE.md) | Viết code theo từng phase (DNS proxy, quản lý quota, offline handler, WebSocket, Tray UI), viết test và script đo hiệu năng M4/F1/F2/M6. | Chạy `pytest` trong `agent/`, kiểm tra `nslookup`, đối chiếu file CSV/TXT trong `docs/measurements/` và chạy thật với server. |
| **Tài liệu & Báo cáo (`docs/`)** | Antigravity (Duy); Claude Code (Trí) | Hỗ trợ tổng hợp khung sườn báo cáo, lập bảng `PRIVACY.md`, cập nhật `DUY-NHIEM-VU.md`, đối chiếu mã nguồn và tài liệu hóa. | Các thành viên đọc chéo, đối chiếu đúng với code trên nhánh `tich-hop` và bổ sung ảnh chụp/minh chứng thật sau demo. |
