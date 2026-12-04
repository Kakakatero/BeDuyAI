"""Đo M4 - CPU và RAM của agent lúc rảnh và lúc có tải DNS, lưu CSV thô làm bằng chứng.

Liên quan OSI: lúc có tải, script gửi liên tục truy vấn DNS (tầng 7) bằng UDP (tầng 4) tới proxy
của agent ở 127.0.0.1 (loopback, tầng 3, gói không ra khỏi máy); proxy chuyển tiếp miền được phép
tới 8.8.8.8:53 qua Internet, miền bị chặn thì trả NXDOMAIN tại chỗ.
Giao thức: DNS qua UDP (tạo tải); đo CPU/RAM thì không dùng mạng (đọc thông tin tiến trình của Windows).

Cách đo (ghi vào báo cáo M4):
  - Chạy agent thật (Agent.run(): DNS proxy, đếm giờ mỗi giây, quét ứng dụng 2 giây/lần, heartbeat,
    WebSocket, API cho Tray UI) trong 1 tiến trình RIÊNG, luật mặc định 6-11 tuổi. Khác service ở chỗ:
    DNS proxy và API nghe ở cổng trống (không phải 53 / 47800), dữ liệu ghi vào thư mục tạm,
    và không có server (server_url trong config không chạy) -> agent ở trạng thái offline, tự thử nối lại.
  - Mỗi giây lấy 1 mẫu bằng psutil: CPU% của tiến trình agent (100% = 1 lõi CPU đầy),
    RAM = Working Set (bộ nhớ thật đang chiếm, cột "Memory" trong Task Manager), số luồng.
  - Pha "idle": không ai dùng DNS. Pha "load": 1 luồng gửi truy vấn DNS liên tục (hết câu này mới gửi câu sau),
    xen kẽ 20 miền được phép và 10 miền bị chặn - giống trình duyệt mở nhiều trang liên tiếp.
  - Mỗi pha mặc định 60 mẫu (đề yêu cầu tối thiểu 30). Bỏ 5 giây đầu sau khi agent khởi động.
Chạy: cd agent && python measure_resources.py [số mẫu mỗi pha, mặc định 60]
Kết quả: docs/measurements/m4_resources_<ngày giờ>.csv (từng giây) và .txt (điều kiện đo + bảng tổng hợp).
"""

import csv
import itertools
import logging
import os
import platform
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

from measure_dns import ALLOWED, OUT_DIR, ask


def free_port(kind):
    """Xin hệ điều hành 1 cổng trống (kind = SOCK_DGRAM cho UDP, SOCK_STREAM cho TCP)."""
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_agent(dns_port, api_port):
    """Tiến trình con: chạy agent thật cho tới khi bị tiến trình cha tắt."""
    from agent_service import Agent
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(Path(os.environ["BEDUYAI_DATA_DIR"]) / "agent.log",
                                                      encoding="utf-8")])
    agent = Agent()
    agent.dns.port = dns_port
    agent.config["local_api_port"] = api_port
    agent.run()


def percentile(values, p):
    """Nội suy tuyến tính giống PERCENTILE.INC của Excel."""
    return statistics.quantiles(values, n=100, method="inclusive")[p - 1]


def main():
    samples = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    data_dir = Path(tempfile.mkdtemp(prefix="beduyai-m4res-"))
    dns_port, api_port = free_port(socket.SOCK_DGRAM), free_port(socket.SOCK_STREAM)
    child = subprocess.Popen([sys.executable, __file__, "--agent", str(dns_port), str(api_port)],
                             env={**os.environ, "BEDUYAI_DATA_DIR": str(data_dir)})
    proxy = ("127.0.0.1", dns_port)
    rows, sent, lost = [], itertools.count(), itertools.count()
    stop_load = threading.Event()

    def load():
        blocked = ["roblox.com", "minecraft.net", "facebook.com", "instagram.com", "epicgames.com",
                   "fortnite.com", "fb.com", "messenger.com", "rbxcdn.com", "fbcdn.net"]
        for domain in itertools.cycle(ALLOWED + blocked):
            if stop_load.is_set():
                return
            next(sent)
            if ask(proxy, domain)[0] is None:
                next(lost)

    try:
        for _ in range(30):  # chờ agent mở xong DNS proxy (tối đa 30 giây)
            if child.poll() is not None:
                sys.exit("Agent dừng ngay khi khởi động - xem lỗi ở trên")
            if ask(proxy, "example.com")[0] is not None:
                break
            time.sleep(1)
        else:
            sys.exit("Agent không mở được DNS proxy sau 30 giây")
        proc = psutil.Process(child.pid)
        # python.exe trong venv chỉ là trình khởi chạy (~4 MB, 0% CPU); agent thật là tiến trình con của nó
        while proc.children():
            proc = proc.children()[0]
        time.sleep(5)  # bỏ giai đoạn khởi động
        proc.cpu_percent(None)  # lần gọi đầu chỉ để đặt mốc
        for phase in ("idle", "load"):
            if phase == "load":
                worker = threading.Thread(target=load, daemon=True)
                worker.start()
            start_sent = next(sent)
            for second in range(1, samples + 1):
                time.sleep(1)
                cpu = proc.cpu_percent(None)
                rows.append({"ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                             "phase": phase, "second": second, "cpu_percent": round(cpu, 2),
                             "rss_mb": round(proc.memory_info().rss / 2**20, 2), "threads": proc.num_threads()})
            if phase == "load":
                stop_load.set()
                worker.join()
                queries = next(sent) - start_sent - 1
    finally:
        child.kill()  # giống bị tắt đột ngột; dữ liệu tạm bị xóa ngay sau đó
        child.wait()
        shutil.rmtree(data_dir, ignore_errors=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"m4_resources_{stamp}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "M4 - CPU và RAM của agent lúc rảnh / lúc có tải DNS",
        f"Thời điểm: {datetime.now():%Y-%m-%d %H:%M:%S} (giờ máy) | {platform.platform()} | "
        f"Python {platform.python_version()} | {psutil.cpu_count()} luồng CPU | "
        f"RAM máy {psutil.virtual_memory().total / 2**30:.1f} GB",
        f"{samples} mẫu mỗi pha, 1 mẫu/giây | agent offline (không có server) | "
        f"tải: {queries} truy vấn DNS trong {samples} giây (~{queries / samples:.0f}/giây), mất {next(lost)}",
        "CPU%: 100% = 1 lõi đầy; chia cho số luồng CPU để ra % của cả máy",
        "",
        f"{'Pha':<6}{'n':>4}{'CPU p50':>9}{'CPU p95':>9}{'CPU max':>9}{'RAM p50':>9}{'RAM max':>9}{'luồng':>7}",
    ]
    for phase in ("idle", "load"):
        part = [r for r in rows if r["phase"] == phase]
        cpu, rss = [r["cpu_percent"] for r in part], [r["rss_mb"] for r in part]
        lines.append(f"{phase:<6}{len(part):>4}{percentile(cpu, 50):>8.2f}%{percentile(cpu, 95):>8.2f}%"
                     f"{max(cpu):>8.2f}%{percentile(rss, 50):>6.1f} MB{max(rss):>6.1f} MB"
                     f"{max(r['threads'] for r in part):>7}")
    text = "\n".join(lines)
    csv_path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nĐã lưu: {csv_path} và .txt cùng tên")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--agent"]:
        run_agent(int(sys.argv[2]), int(sys.argv[3]))
    else:
        main()
