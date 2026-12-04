"""Đo M4 - độ trễ DNS khi có và không có agent (p50/p95), lưu CSV thô làm bằng chứng.

Liên quan OSI: thông điệp DNS ở tầng 7, đi trong gói UDP (tầng 4) cổng 53, trong gói IP (tầng 3).
  Không agent : máy đo --UDP--> DNS thật 8.8.8.8:53 --> trả lời          (1 lượt đi-về qua Internet)
  Có agent    : máy đo --UDP--> proxy ở 127.0.0.1 (loopback, gói không ra khỏi máy)
                --> proxy hỏi tiếp 8.8.8.8:53 --> proxy gửi lại câu trả lời
  Miền bị chặn: proxy trả NXDOMAIN (RCODE 3) ngay, không ra Internet.
Giao thức: DNS qua UDP.

Cách đo (ghi vào báo cáo M4):
  - Dùng đúng đối tượng Agent như service thật: luật mặc định 6-11 tuổi (chặn 6 nhóm, SafeSearch bật),
    ghi dòng CHẶN vào agent.log và sự kiện blocked_domain vào SQLite. Khác service ở 2 chỗ:
    proxy nghe ở 1 cổng trống thay vì 53, và dữ liệu ghi vào thư mục tạm (xóa khi đo xong).
  - 1 mẫu = thời gian từ lúc gửi gói query tới lúc nhận gói trả lời đúng ID (time.perf_counter).
  - Hỏi thẳng bằng UDP, không qua DNS Client của Windows -> cache của Windows không xen vào.
  - Làm nóng: hỏi mỗi tên miền 1 lần trước (không tính) để cache của 8.8.8.8 đã có sẵn,
    nên 2 điều kiện so được với nhau (trường hợp "cache ấm, máy không tải, hỏi lần lượt từng câu").
  - Xen kẽ không agent / có agent theo từng tên miền, đổi thứ tự mỗi vòng: mạng chậm lúc nào thì cả 2 cùng chịu.
  - Quá 2 giây không trả lời = mất gói: ghi vào CSV (ok = 0), không tính vào p50/p95.
  - p50/p95 nội suy tuyến tính giữa 2 mẫu gần nhất, giống hàm PERCENTILE.INC của Excel (kiểm lại được từ CSV).
Chạy: cd agent && python measure_dns.py [số vòng, mặc định 5]
Kết quả: docs/measurements/m4_dns_<ngày giờ>.csv (từng mẫu) và .txt (điều kiện đo + bảng tổng hợp).
"""

import csv
import logging
import os
import platform
import shutil
import socket
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from agent_service import AGENT_DIR, Agent
from dns_proxy import A, make_query

OUT_DIR = AGENT_DIR.parent / "docs" / "measurements"
TIMEOUT = 2.0
# Tên miền trung tính / giáo dục: không thuộc 6 nhóm bị chặn, không bị đổi hướng SafeSearch
ALLOWED = ["wikipedia.org", "python.org", "khanacademy.org", "w3schools.com", "github.com",
           "stackoverflow.com", "mozilla.org", "microsoft.com", "bbc.co.uk", "nasa.gov",
           "who.int", "britannica.com", "coursera.org", "duolingo.com", "nationalgeographic.com",
           "vnexpress.net", "tuoitre.vn", "moet.gov.vn", "hcmus.edu.vn", "example.com"]
CONDITIONS = ("direct", "via_agent", "via_agent_blocked")


def ask(server, domain):
    """Gửi 1 query A qua UDP tới server (IP, cổng). Trả về (mili-giây, RCODE), hoặc (None, None) nếu mất gói."""
    query_id = os.urandom(2)  # ID ngẫu nhiên: chỉ nhận đúng gói trả lời của câu hỏi này
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(TIMEOUT)
        start = time.perf_counter()
        try:
            sock.sendto(make_query(query_id, domain, A), server)
            while True:
                data, _ = sock.recvfrom(4096)
                if data[:2] == query_id:
                    return (time.perf_counter() - start) * 1000, data[3] & 0x0F  # 4 bit cuối byte 3 = RCODE
        except OSError:  # hết 2 giây, hoặc Windows báo cổng đích không mở
            return None, None


def sample(rnd, condition, domain, ms, rcode):
    return {"ts_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "round": rnd,
            "condition": condition, "domain": domain,
            "latency_ms": None if ms is None else round(ms, 3), "rcode": rcode, "ok": int(ms is not None)}


def summarize(rows, condition):
    values = sorted(r["latency_ms"] for r in rows if r["condition"] == condition and r["ok"])
    q = statistics.quantiles(values, n=100, method="inclusive")  # q[49] = p50, q[94] = p95
    return {"n": len(values), "lost": sum(1 for r in rows if r["condition"] == condition and not r["ok"]),
            "min": values[0], "p50": q[49], "p95": q[94], "max": values[-1], "mean": statistics.fmean(values)}


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    data_dir = Path(tempfile.mkdtemp(prefix="beduyai-m4-"))
    os.environ["BEDUYAI_DATA_DIR"] = str(data_dir)  # không đụng dữ liệu thật ở C:/ProgramData/BeDuyAI
    # Ghi log giống service thật: chỉ ra file (service không có cửa sổ dòng lệnh). Đặt trước khi tạo Agent.
    logging.basicConfig(level=logging.INFO, handlers=[logging.FileHandler(data_dir / "agent.log", encoding="utf-8")],
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    agent = Agent()
    upstream = (agent.config["dns_upstream"], 53)
    # Miền bị chặn để thử: lấy từ nhóm game và mạng xã hội (an toàn), không dùng nhóm người lớn / cờ bạc
    blocked = [d for group in ("game", "social") for d in agent.categories[group]["domains"][:5]]
    for d in ALLOWED:
        assert agent.dns.decide(d) is None, f"{d} đang bị luật chặn -> chọn miền khác"
    for d in blocked:
        assert agent.dns.decide(d), f"{d} không bị chặn -> chọn miền khác"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:  # xin hệ điều hành 1 cổng UDP trống
        free.bind(("127.0.0.1", 0))
        agent.dns.port = free.getsockname()[1]
    agent.dns.start()
    proxy = ("127.0.0.1", agent.dns.port)
    rows = []
    try:
        if all(ask(upstream, d)[0] is None for d in ALLOWED):  # làm nóng cache của 8.8.8.8, không tính
            sys.exit(f"Không hỏi được {upstream[0]} - máy có mạng không?")
        for rnd in range(1, rounds + 1):
            for d in ALLOWED:
                pair = [("direct", upstream), ("via_agent", proxy)]
                for condition, server in (pair if rnd % 2 else pair[::-1]):
                    rows.append(sample(rnd, condition, d, *ask(server, d)))
            for d in blocked:
                rows.append(sample(rnd, "via_agent_blocked", d, *ask(proxy, d)))
    finally:
        agent.dns.stop()
        agent.cache.close()
        logging.shutdown()
        shutil.rmtree(data_dir, ignore_errors=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"m4_dns_{stamp}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    stats = {c: summarize(rows, c) for c in CONDITIONS}
    wrong = sum(1 for r in rows if r["ok"] and r["rcode"] != (3 if r["condition"] == "via_agent_blocked" else 0))
    lines = [
        "M4 - Độ trễ DNS có / không có agent",
        f"Thời điểm: {datetime.now():%Y-%m-%d %H:%M:%S} (giờ máy) | {platform.platform()} | Python {platform.python_version()}",
        f"DNS thật: {upstream[0]}:53 | proxy agent: 127.0.0.1:{proxy[1]} (UDP, IPv4) | {rounds} vòng | "
        "cache 8.8.8.8 đã làm nóng | hỏi lần lượt, máy không tải",
        f"Miền được phép ({len(ALLOWED)}): {', '.join(ALLOWED)}",
        f"Miền bị chặn ({len(blocked)}): {', '.join(blocked)}",
        "",
        f"{'Điều kiện':<19}{'n':>5}{'mất':>5}{'min':>9}{'p50':>9}{'p95':>9}{'max':>9}{'TB':>9}  (ms)",
    ]
    for c, s in stats.items():
        lines.append(f"{c:<19}{s['n']:>5}{s['lost']:>5}" + "".join(f"{s[k]:>9.2f}" for k in ("min", "p50", "p95", "max", "mean")))
    lines += [
        f"Agent làm chậm thêm (via_agent - direct): p50 {stats['via_agent']['p50'] - stats['direct']['p50']:+.2f} ms, "
        f"p95 {stats['via_agent']['p95'] - stats['direct']['p95']:+.2f} ms",
        f"Trả lời sai mã mong đợi (được phép: RCODE 0, bị chặn: RCODE 3 = NXDOMAIN): {wrong}",
    ]
    text = "\n".join(lines)
    csv_path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nĐã lưu: {csv_path} và .txt cùng tên")


if __name__ == "__main__":
    main()
