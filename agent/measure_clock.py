"""Thử M6 tự động - đổi giờ Windows trong lúc agent đếm giờ: lùi 3 giờ, lùi về hôm qua, tiến sang ngày mai.

Liên quan OSI: không đo mạng. Script hỏi bộ đếm của agent qua API nội bộ http://127.0.0.1:<cổng>/status
(HTTP tầng 7 trên TCP tầng 4, địa chỉ loopback: gói không ra khỏi máy), giống Tray UI hỏi 2 giây/lần.
Giao thức: HTTP tới API nội bộ của agent.

Cách thử:
  - Chạy agent thật trong tiến trình riêng (giống F1: quota 24 giờ, không nối server, dữ liệu ở thư mục tạm),
    script đóng vai Tray UI báo trẻ đang dùng máy (idle=0) nên agent đếm liên tục.
  - Đổi giờ Windows bằng lệnh Set-Date của PowerShell, mốc tính theo giờ thật (không cộng dồn):
    dùng 60 giây -> lùi 3 giờ, dùng 30 giây -> lùi về hôm qua, dùng 10 giây -> tiến sang ngày mai, dùng 10 giây.
  - Giờ thật = giờ máy lúc bắt đầu + thời gian đã trôi theo time.monotonic() (đổi giờ không ảnh hưởng monotonic).
  - Cuối cùng (kể cả khi lỗi) script đặt lại giờ máy = giờ thật, rồi thử đồng bộ lại với máy chủ giờ (w32tm).
Cần quyền Administrators: chạy trong PowerShell "Run as administrator".
Chạy: cd agent && python measure_clock.py
Kết quả: docs/measurements/m6_clock_<ngày giờ>.csv (từng bước) và .txt (kết luận).
"""

import csv
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from measure_dns import OUT_DIR
from measure_resources import free_port
from measure_with_server import kill_tree, wait_for

# (tên bước, giờ máy đặt thành = giờ thật + độ lệch, số giây dùng máy sau khi đổi)
STEPS = [("bắt đầu", None, 60), ("lùi 3 giờ", timedelta(hours=-3), 30),
         ("lùi về hôm qua", timedelta(days=-1), 10), ("tiến sang ngày mai", timedelta(days=1), 10)]


def set_clock(when):
    """Đặt giờ Windows (giờ địa phương). Cần quyền Administrators."""
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Set-Date -Date ([datetime]'{when.isoformat(timespec='milliseconds')}') | Out-Null"],
                   check=True, timeout=30)


def main():
    data_dir = Path(tempfile.mkdtemp(prefix="beduyai-m6-"))
    dns_port, api_port, dead_port = (free_port(socket.SOCK_DGRAM), free_port(socket.SOCK_STREAM),
                                     free_port(socket.SOCK_STREAM))
    child = subprocess.Popen([sys.executable, "measure_quota_accuracy.py", "--agent",
                              str(dns_port), str(api_port), str(dead_port)],
                             env={**os.environ, "BEDUYAI_DATA_DIR": str(data_dir)})
    wall0, mono0 = datetime.now(), time.monotonic()

    def real_now():
        return wall0 + timedelta(seconds=time.monotonic() - mono0)

    def status():
        token = (data_dir / "local_token").read_text("utf-8").strip()
        return httpx.get(f"http://127.0.0.1:{api_port}/status", params={"idle": 0},
                         headers={"X-Agent-Token": token}, timeout=2).json()

    rows, restored = [], None
    try:
        if not wait_for(status, 30, 0.5):
            sys.exit("Agent không mở được API nội bộ sau 30 giây")
        for name, shift, seconds in STEPS:
            before = status()["used_sec"]
            if shift is not None:
                set_clock(real_now() + shift)
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                status()  # giống Tray UI: báo trẻ đang dùng máy
                time.sleep(2)
            s = status()
            rows.append({"step": name, "clock": datetime.now().isoformat(timespec="seconds"),
                         "real": real_now().isoformat(timespec="seconds"), "used_before": before,
                         "used_after": s["used_sec"], "state": s["state"]})
            print(rows[-1], flush=True)
    finally:
        kill_tree(child)
        try:
            set_clock(real_now())
            restored = (datetime.now() - real_now()).total_seconds()
            subprocess.run(["w32tm", "/resync", "/force"], capture_output=True, timeout=20)
        except Exception as e:  # không trả được giờ: báo to để người chạy tự sửa
            print(f"!!! CHƯA TRẢ ĐƯỢC GIỜ MÁY ({e}). Vào Settings -> Time & language -> Sync now", flush=True)
        shutil.rmtree(data_dir, ignore_errors=True)

    by_step = {r["step"]: r for r in rows}
    start, back3, yesterday, tomorrow = (by_step[s[0]] for s in STEPS)
    checks = [
        ("Lùi 3 giờ: vẫn đếm tiếp, không về 0",
         back3["used_after"] >= start["used_after"] + 25),
        ("Lùi về hôm qua: không về 0 (trẻ không được thêm giờ)",
         yesterday["used_after"] >= back3["used_after"]),
        ("Tiến sang ngày mai: bộ đếm về 0, quota mới (giới hạn đã biết, cần quyền Administrators)",
         tomorrow["used_after"] < yesterday["used_after"]),
    ]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"m6_clock_{stamp}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        "M6 - Đổi giờ Windows trong lúc agent đếm giờ",
        f"Thời điểm: {datetime.now():%Y-%m-%d %H:%M:%S} (giờ máy) | {platform.platform()} | Python {platform.python_version()}",
        "Agent thật, dữ liệu ở thư mục tạm; script đóng vai Tray UI (idle=0); đổi giờ bằng Set-Date.",
        "",
        *[f"{r['step']:<20} giờ máy {r['clock']} | giờ thật {r['real']} | used_sec {r['used_before']} -> {r['used_after']}"
          for r in rows],
        "",
        *[f"{'ĐÚNG NHƯ THIẾT KẾ' if ok else 'KHÁC THIẾT KẾ'}: {text}" for text, ok in checks],
        f"Trả giờ máy: {'lệch ' + format(restored, '+.1f') + ' giây so với giờ thật' if restored is not None else 'LỖI, phải sửa tay'}",
    ]
    text = "\n".join(lines)
    csv_path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print("\n" + text + f"\n\nĐã lưu: {csv_path} và .txt cùng tên")


if __name__ == "__main__":
    main()
