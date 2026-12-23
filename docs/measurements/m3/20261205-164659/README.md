# Bằng chứng M3 ngày 05/12/2026

Commit được thử: `7dc7274ee7f73cfeb8a6501527dd0f8c48348279`.

- `results.json`: DNS đối chứng, DoH, IP, CONNECT proxy, PING đổi tên.
- `local-results.json`: token không nâng quyền, quyền registry/file, hosts `.test`, Tray thật bị tắt.
- `hosts-acl.json`, `agent-acl.json`: quyền file/thư mục quan sát trên chính máy thử.
- `cleanup.json`, `dns-after.json`: hosts không còn dấu thử, hash file và DNS sau thử.
- `environment.json`: hash mã nguồn, điều kiện và thư viện đã bổ sung.
- `probe_m3.py`, `probe_m3_local.py`: bản script đã chạy trên máy này; đường dẫn gốc và thư mục dữ liệu ghi đúng môi trường lúc đo, không phải bộ cài triển khai.

Lệnh đã dùng:

```powershell
& 'D:\BeDuyAI\repo\.venv\Scripts\python.exe' -m pip install -r 'D:\BeDuyAI\repo\agent\requirements.txt'
& 'D:\BeDuyAI\repo\.venv\Scripts\python.exe' 'D:\PlantaLan\git_folder\tmp\beduyai-m3-20261205\probe_m3.py'
& 'D:\BeDuyAI\repo\.venv\Scripts\python.exe' 'D:\PlantaLan\git_folder\tmp\beduyai-m3-20261205\probe_m3_local.py'
```

Script thứ hai thêm một tên `.test` vào hosts rồi hoàn nguyên bằng `finally`; chạy lại sẽ tạo phép đo mới, không phải hành động chỉ đọc. Không dùng script này để chứng minh Service chạy SYSTEM hay kiểm thử tài khoản trẻ riêng. Không khởi động lại, không boot USB, không đổi DNS của máy, không cài Service. Kết quả không có ảnh chụp UI.
