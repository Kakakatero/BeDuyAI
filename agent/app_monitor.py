"""App Monitor - Giám sát ứng dụng đang chạy trên máy của trẻ và đóng ứng dụng bị chặn.

Liên quan OSI: file này KHÔNG gửi gói tin. Nó làm việc với tiến trình và file trên máy.
Kết quả được agent_service.py ghi thành sự kiện rồi gửi lên server bằng HTTP (tầng 7):
"blocked_app" (ứng dụng bị chặn), "app_start" / "app_stop" (app mở / tắt, cho báo cáo top 10 app).
Giao thức: không có.

Nhận ra ứng dụng bằng 2 cách:
  1. Tên tiến trình (vd "robloxplayerbeta.exe"): nhanh, nhưng trẻ ĐỔI TÊN file là qua mặt được.
  2. SHA-256 của file .exe: "dấu vân tay" 64 ký tự hex tính từ TOÀN BỘ nội dung file.
     Đổi tên file -> nội dung không đổi -> SHA-256 không đổi -> vẫn nhận ra.
     Sửa dù 1 byte (hoặc ứng dụng cập nhật bản mới) -> SHA-256 khác hẳn.
  => Luật chặn có thể ghi cả tên lẫn SHA-256: khớp 1 trong 2 là chặn.
     Đổi tên thì bị bắt bằng SHA-256; cập nhật bản mới thì bị bắt bằng tên.
  Danh sách cho phép (allowed_apps) CHỈ dùng SHA-256, vì nếu cho phép theo tên thì
  trẻ đổi game.exe thành notepad.exe là chạy được.

Lưu ý: SHA-256 của file .exe khác với HMAC ký policy. SHA-256 ai cũng tính được
(chỉ để nhận dạng file); HMAC cần khóa bí mật (để chứng minh policy do server gửi).
"""

import hashlib
import os
import time

import psutil
import win32ts

# Không đụng tới file trong thư mục Windows: tài khoản thường (trẻ) không ghi được vào đó
# nên không thể đặt game đã đổi tên vào, và đóng nhầm tiến trình hệ thống có thể làm treo máy.
SYSTEM_ROOT = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")) + os.sep


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def decide(name, sha256, policy):
    """Trả về (luật bị khớp, "sha256" | "name") nếu ứng dụng bị chặn, None nếu cho phép."""
    if sha256 and sha256 in {(a.get("sha256") or "").lower() for a in policy.get("allowed_apps", [])}:
        return None
    for rule in policy.get("blocked_apps", []):
        if sha256 and (rule.get("sha256") or "").lower() == sha256:
            return rule, "sha256"
        if (rule.get("name") or "").lower() == name.lower():
            return rule, "name"
    return None


def track_apps(running, names, mono):
    """So danh sách app lần quét này với lần trước để biết app nào vừa mở, vừa tắt.

    running: {tên app: lúc mở (monotonic)} của lần quét trước, được cập nhật tại chỗ.
    names  : tập tên app đang chạy bây giờ.
    Trả về (started, stopped): [tên app vừa mở], [(tên app vừa tắt, số giây đã chạy)].
    """
    started = sorted(n for n in names if n not in running)
    stopped = [(n, int(mono - running.pop(n))) for n in sorted(running) if n not in names]
    for n in started:
        running[n] = mono
    return started, stopped


class AppMonitor:
    def __init__(self):
        self._hash_cache = {}  # đường dẫn exe -> (thời điểm sửa, kích thước, sha256): không tính lại mỗi lần quét
        self.running = {}      # app đang chạy -> lúc mở (monotonic), để tính thời lượng khi tắt

    def file_hash(self, path):
        try:
            st = os.stat(path)
            cached = self._hash_cache.get(path)
            if cached and cached[:2] == (st.st_mtime_ns, st.st_size):
                return cached[2]
            digest = sha256_file(path)
        except OSError:
            return None  # không đọc được file -> chỉ còn so theo tên
        self._hash_cache[path] = (st.st_mtime_ns, st.st_size, digest)
        return digest

    def forget(self):
        """wipe_data: quên app đã chạy trước lúc xóa. App nào còn mở thì lần quét sau ghi app_start như lúc
        agent vừa khởi động, nên app_stop của nó không tính số giây trước lúc xóa."""
        self._hash_cache.clear()
        self.running.clear()

    def scan(self, policy, mono=None):
        """Quét tiến trình trong phiên đăng nhập đang dùng: đóng ứng dụng bị chặn, ghi nhận app mở/tắt.

        Trả về (closed, started, stopped):
          closed : ứng dụng vừa bị đóng, để agent giải thích cho trẻ và ghi sự kiện "blocked_app"
          started: tên ứng dụng vừa mở -> sự kiện "app_start"
          stopped: [(tên, số giây đã chạy)] ứng dụng vừa tắt -> sự kiện "app_stop"
        """
        session = win32ts.WTSGetActiveConsoleSessionId()
        blocking = bool(policy.get("blocked_apps"))
        closed, names = [], set()
        # Chưa ai đăng nhập -> names rỗng -> mọi app đang ghi nhận được tính là đã tắt
        for proc in (psutil.process_iter(["name", "exe"]) if session != 0xFFFFFFFF else []):
            name, exe = proc.info["name"], proc.info["exe"]
            if not exe or os.path.normcase(exe).startswith(SYSTEM_ROOT):
                continue
            try:
                if win32ts.ProcessIdToSessionId(proc.pid) != session:
                    continue  # tiến trình của service (phiên 0) hoặc của người dùng khác
            except Exception:
                continue  # tiến trình vừa thoát
            # Chỉ tính SHA-256 khi phụ huynh có chặn app (tính hash mọi file exe khá chậm)
            sha256 = self.file_hash(exe) if blocking else None
            verdict = decide(name, sha256, policy) if blocking else None
            if not verdict:
                names.add(name.lower())
                continue
            try:
                proc.kill()
            except psutil.Error:
                names.add(name.lower())
                continue  # đã thoát hoặc không đủ quyền
            rule, matched_by = verdict
            closed.append({
                "name": name,
                "label": rule.get("label") or rule.get("name") or name,
                "matched_by": matched_by,
                # Khớp bằng SHA-256 nhưng tên khác tên trong luật -> trẻ đã đổi tên file
                "renamed": matched_by == "sha256" and bool(rule.get("name")) and rule["name"].lower() != name.lower(),
                "sha256": sha256,
            })
        started, stopped = track_apps(self.running, names, time.monotonic() if mono is None else mono)
        return closed, started, stopped
