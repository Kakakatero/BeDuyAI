"""Đo F1 - sai số đếm giờ của agent (đề: sai không quá ±30 giây mỗi giờ), lưu CSV thô làm bằng chứng.

Liên quan OSI: không đo mạng. Script hỏi trạng thái agent qua API nội bộ http://127.0.0.1:<cổng>/status
(HTTP tầng 7 trên TCP tầng 4, địa chỉ loopback: gói không ra khỏi máy), giống Tray UI hỏi 2 giây/lần.
Giao thức: HTTP tới API nội bộ của agent.

Cách đo:
  - Chạy agent thật (Agent.run: đếm giờ mỗi giây, DNS proxy, quét app, heartbeat) trong tiến trình riêng,
    quota tạm đặt 24 giờ để không bị khóa giữa chừng, không nối server (chưa ghép đôi). Dữ liệu ở thư mục tạm.
  - Script đóng vai Tray UI: 2 giây hỏi /status 1 lần với idle=0 (trẻ đang dùng máy), nên agent đếm liên tục.
  - Đồng hồ chuẩn: time.perf_counter() của script. Mỗi phút ghi used_sec của agent và thời gian thật đã trôi.
  - Sai số = (used_sec cuối - used_sec đầu) - (thời gian thật giữa 2 lần đọc), quy ra giây/giờ.
    used_sec là số nguyên nên mỗi lần đọc lệch tối đa 1 giây.
  - Script giữ máy không ngủ trong lúc đo (SetThreadExecutionState); gập máy hoặc bấm Sleep thì vẫn ngủ.
Chạy: cd agent && python measure_quota_accuracy.py [số phút, mặc định 60]
Kết quả: docs/measurements/f1_quota_<ngày giờ>.csv (mỗi phút) và .txt (điều kiện đo + kết luận).
"""

import csv
import ctypes
import logging
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx

from measure_dns import OUT_DIR
from measure_resources import free_port
from measure_with_server import kill_tree, wait_for

ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
MAX_GAP = 10  # 2 lần hỏi cách nhau quá 10 giây = máy ngủ hoặc treo -> lượt đo không dùng được


def run_agent(dns_port, api_port, dead_port):
    """Tiến trình con: agent thật, quota 24 giờ, server trỏ vào cổng không có ai nghe."""
    from agent_service import Agent
    from websocket_client import ws_url
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(Path(os.environ["BEDUYAI_DATA_DIR"]) / "measure.log",
                                                      encoding="utf-8")])
    agent = Agent()
    agent.dns.port = dns_port
    agent.config["local_api_port"] = api_port
    agent.link.server_url = f"http://127.0.0.1:{dead_port}"
    agent.ws.url = ws_url(agent.link.server_url, agent.config["device_id"])
    agent.policy = dict(agent.policy, quota_minutes={"weekday": 1440, "weekend": 1440}, schedule=None)
    agent.run()


def main():
    minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    data_dir = Path(tempfile.mkdtemp(prefix="beduyai-f1-"))
    dns_port, api_port, dead_port = (free_port(socket.SOCK_DGRAM), free_port(socket.SOCK_STREAM),
                                     free_port(socket.SOCK_STREAM))
    # Giữ cả màn hình: máy Modern Standby vẫn ngủ khi màn hình tự tắt dù đã có ES_SYSTEM_REQUIRED
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
    child = subprocess.Popen([sys.executable, __file__, "--agent", str(dns_port), str(api_port), str(dead_port)],
                             env={**os.environ, "BEDUYAI_DATA_DIR": str(data_dir)})

    def status():
        token = (data_dir / "local_token").read_text("utf-8").strip()
        return httpx.get(f"http://127.0.0.1:{api_port}/status", params={"idle": 0},
                         headers={"X-Agent-Token": token}, timeout=2).json()

    rows = []
    try:
        if not wait_for(status, 30, 0.5):
            sys.exit("Agent không mở được API nội bộ sau 30 giây")
        time.sleep(5)  # bỏ giai đoạn khởi động
        start, used_start = time.perf_counter(), status()["used_sec"]
        next_row, last_poll, gaps = 0.0, 0.0, []
        while next_row <= minutes * 60:  # dòng cuối ghi ở phút thứ `minutes`
            elapsed = time.perf_counter() - start
            if elapsed - last_poll > MAX_GAP:
                gaps.append((round(last_poll / 60, 1), round(elapsed - last_poll)))  # (phút, số giây mất)
            last_poll = elapsed
            s = status()  # giống Tray UI: báo trẻ đang dùng máy
            if elapsed >= next_row:
                rows.append({"minute": round(elapsed / 60, 2), "real_sec": round(elapsed, 1),
                             "counted_sec": s["used_sec"] - used_start, "state": s["state"],
                             "diff_sec": round(s["used_sec"] - used_start - elapsed, 1)})
                print(f"phút {elapsed / 60:5.1f}: thật {elapsed:7.1f} s, agent đếm {s['used_sec'] - used_start:5d} s, "
                      f"lệch {rows[-1]['diff_sec']:+.1f} s", flush=True)
                next_row += 60
            time.sleep(2)
    finally:
        kill_tree(child)
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        shutil.rmtree(data_dir, ignore_errors=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"f1_quota_{stamp}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    last = rows[-1]
    per_hour = last["diff_sec"] / last["real_sec"] * 3600
    lines = [
        "F1 - Sai số đếm giờ của agent",
        f"Thời điểm: {datetime.now():%Y-%m-%d %H:%M:%S} (giờ máy) | {platform.platform()} | Python {platform.python_version()}",
        f"Thời gian đo: {last['real_sec']:.0f} giây | agent đếm được: {last['counted_sec']} giây | "
        f"trạng thái cuối: {last['state']}",
        f"Lệch: {last['diff_sec']:+.1f} giây, quy ra {per_hour:+.1f} giây/giờ (đề: không quá ±30 giây/giờ) -> "
        + (f"KHÔNG HỢP LỆ: máy ngủ hoặc treo (phút, số giây) {gaps}; agent không tính lúc máy ngủ nên lệch, đo lại"
           if gaps else ("ĐẠT" if abs(per_hour) <= 30 else "KHÔNG ĐẠT")),
        "used_sec là số nguyên nên mỗi lần đọc lệch tối đa 1 giây; đồng hồ chuẩn là time.perf_counter() của script.",
    ]
    text = "\n".join(lines)
    csv_path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print("\n" + text + f"\n\nĐã lưu: {csv_path} và .txt cùng tên")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--agent"]:
        run_agent(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    else:
        main()
