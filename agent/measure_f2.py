"""Đo F2 - agent chặn được bao nhiêu trong tập 50 miền cần chặn, có chặn nhầm miền giáo dục nào không.

Đề: chặn ≥ 95% tập 50 miền (tức ≥ 48 miền), không chặn nhầm miền nào trong 20 miền giáo dục.
Liên quan OSI: thông điệp DNS ở tầng 7, đi trong gói UDP (tầng 4) cổng 53, trong gói IP (tầng 3).
  Script gửi câu hỏi A tới proxy của agent ở 127.0.0.1 (loopback, gói không ra khỏi máy):
  - miền bị chặn: proxy trả NXDOMAIN (RCODE 3) ngay, không hỏi ra Internet;
  - miền được phép: proxy hỏi tiếp 8.8.8.8:53 rồi gửi lại câu trả lời (RCODE 0).
  Mỗi miền cũng được hỏi thẳng 8.8.8.8 để biết miền đó có tồn tại thật không.
Giao thức: DNS qua UDP.

Cách đo:
  - Dùng đúng đối tượng Agent như service thật, luật mặc định 6-11 tuổi trong config.json
    (chặn 6 nhóm, SafeSearch bật). Proxy nghe ở 1 cổng trống thay vì 53; dữ liệu ở thư mục tạm.
  - Kết quả mỗi miền lấy từ 2 nguồn và phải khớp nhau: mã RCODE trong gói trả lời,
    và hành động agent tự ghi (block / safesearch / allow, giống dòng dns_log trong SQLite).
  - Tập thử viết sẵn bên dưới TRƯỚC khi chạy, không sửa theo blocked_domains.json:
    có miền con (www., m., vt., chat. ...) để thử luật "cả miền con", có miền Trí đoán chưa có trong danh sách.
    Riêng nhóm adult là miền mô phỏng .example lấy từ blocked_domains.json (đề cấm nộp miền người lớn thật),
    chắc chắn bị chặn nên chỉ thử được cơ chế; vì vậy script in thêm tỉ lệ tính riêng trên miền thật.
    Nếu đề có phụ lục tập thử chính thức thì thay 2 danh sách này rồi chạy lại.
Chạy: cd agent && python measure_f2.py
Kết quả: docs/measurements/f2_block_<ngày giờ>.csv (từng miền) và .txt (điều kiện đo + kết luận).
"""

import csv
import logging
import os
import platform
import shutil
import socket
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from agent_service import Agent
from measure_dns import OUT_DIR, ask

# 50 miền trẻ 6-11 tuổi không nên vào, chia theo 6 nhóm của đề
MUST_BLOCK = {
    "social": ["www.facebook.com", "m.facebook.com", "www.instagram.com", "www.tiktok.com", "vt.tiktok.com",
               "chat.zalo.me", "twitter.com", "web.telegram.org", "www.reddit.com", "discord.com"],
    "game": ["www.roblox.com", "poki.com", "www.y8.com", "store.steampowered.com", "www.minecraft.net",
             "www.crazygames.com", "lienquan.garena.vn", "agar.io", "slither.io", "gamevui.vn"],
    "streaming": ["www.netflix.com", "www.twitch.tv", "fptplay.vn", "vieon.vn", "www.dailymotion.com",
                  "www.bilibili.tv", "www.iq.com", "www.disneyplus.com"],
    "shopping": ["shopee.vn", "www.lazada.vn", "tiki.vn", "www.amazon.com", "www.ebay.com",
                 "www.aliexpress.com", "www.temu.com", "sendo.vn"],
    "gambling": ["www.bet365.com", "www.pokerstars.com", "1xbet.com", "www.888casino.com",
                 "www.williamhill.com", "stake.com", "fun88.com"],
    "adult": ["www.nguoi-lon01.example", "m.nguoi-lon02.example", "nguoi-lon03.example", "www.nguoi-lon04.example",
              "nguoi-lon05.example", "video.nguoi-lon06.example", "nguoi-lon07.example"],
}
# 20 miền học tập trẻ hay dùng: không được chặn. Có vài miền con của Google vì SafeSearch đổi hướng
# www.google.com, phải chắc là Classroom, Dịch không bị ảnh hưởng.
EDUCATION = ["vi.wikipedia.org", "www.khanacademy.org", "scratch.mit.edu", "code.org", "www.duolingo.com",
             "kids.nationalgeographic.com", "www.britannica.com", "olm.vn", "hocmai.vn", "vietjack.com",
             "loigiaihay.com", "violympic.vn", "ioe.vn", "classroom.google.com", "translate.google.com",
             "zoom.us", "teams.microsoft.com", "kahoot.it", "quizizz.com", "azota.vn"]
TRIES = 3  # UDP có thể mất gói: hỏi lại tối đa 3 lần


def ask_retry(server, domain):
    """ask() của M4, hỏi lại nếu mất gói. Trả về RCODE, hoặc None nếu cả 3 lần đều mất."""
    for _ in range(TRIES):
        _, rcode = ask(server, domain)
        if rcode is not None:
            return rcode
    return None


def main():
    data_dir = Path(tempfile.mkdtemp(prefix="beduyai-f2-"))
    os.environ["BEDUYAI_DATA_DIR"] = str(data_dir)  # không đụng dữ liệu thật ở C:/ProgramData/BeDuyAI
    logging.basicConfig(level=logging.INFO, handlers=[logging.FileHandler(data_dir / "agent.log", encoding="utf-8")],
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    agent = Agent()
    total_entries = sum(len(c["domains"]) for c in agent.categories.values())
    upstream = (agent.config["dns_upstream"], 53)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:  # xin hệ điều hành 1 cổng UDP trống
        free.bind(("127.0.0.1", 0))
        agent.dns.port = free.getsockname()[1]
    agent.dns.start()
    proxy = ("127.0.0.1", agent.dns.port)
    tests = [("must_block", group, d) for group, domains in MUST_BLOCK.items() for d in domains]
    tests += [("education", "", d) for d in EDUCATION]
    rows = []
    try:
        if ask_retry(upstream, "example.com") is None:
            sys.exit(f"Không hỏi được {upstream[0]} - máy có mạng không?")
        for test_set, group, domain in tests:
            agent.dns.drain_queries()
            rcode = ask_retry(proxy, domain)
            actions = [a for _, d, _, a in agent.dns.drain_queries() if d == domain]
            action = actions[-1] if actions else "lost"
            # Tự kiểm: agent ghi "block" thì gói trả lời phải là NXDOMAIN (RCODE 3);
            # NXDOMAIN mà agent không chặn thì chỉ có thể do DNS thật trả (miền không tồn tại)
            assert action != "block" or rcode == 3, (domain, action, rcode)
            assert rcode != 3 or action in ("block", "allow"), (domain, action, rcode)
            verdict = agent.dns.decide(domain)
            rows.append({"set": test_set, "group": group, "domain": domain, "action": action, "proxy_rcode": rcode,
                         "upstream_rcode": ask_retry(upstream, domain),
                         "rule": verdict[0] if verdict else "", "category": verdict[1] if verdict else ""})
    finally:
        agent.dns.stop()
        agent.cache.close()
        logging.shutdown()
        shutil.rmtree(data_dir, ignore_errors=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"f2_block_{stamp}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    must = [r for r in rows if r["set"] == "must_block"]
    edu = [r for r in rows if r["set"] == "education"]
    blocked = [r for r in must if r["action"] == "block"]
    missed = [r for r in must if r["action"] != "block"]
    wrong_group = [r for r in blocked if r["category"] != r["group"]]
    false_blocks = [r for r in edu if r["action"] == "block"]
    edu_unchecked = [r for r in edu if r["action"] != "block" and r["upstream_rcode"] != 0]  # miền không tồn tại / mất gói
    rate = len(blocked) / len(must) * 100
    real = [r for r in must if not r["domain"].endswith(".example")]  # bỏ miền mô phỏng
    real_blocked = [r for r in real if r["action"] == "block"]
    ok = rate >= 95 and not false_blocks
    lines = [
        "F2 - Tỉ lệ chặn tập 50 miền, chặn nhầm 20 miền giáo dục",
        f"Thời điểm: {datetime.now():%Y-%m-%d %H:%M:%S} (giờ máy) | {platform.platform()} | Python {platform.python_version()}",
        f"Luật: mặc định 6-11 tuổi, chặn {len(agent.categories)} nhóm, {total_entries} mục trong blocked_domains.json "
        f"(đề: đúng 6 nhóm, tối thiểu 200 mục), SafeSearch bật | proxy 127.0.0.1:{proxy[1]} (UDP), DNS thật {upstream[0]}",
        "",
        f"Chặn: {len(blocked)}/{len(must)} = {rate:.0f}% (đề: ≥ 95%)",
        f"  Chỉ tính miền thật (bỏ {len(must) - len(real)} miền mô phỏng .example): "
        f"{len(real_blocked)}/{len(real)} = {len(real_blocked) / len(real) * 100:.1f}%",
    ]
    lines += [f"  Lọt: {r['domain']} (nhóm {r['group']}, agent: {r['action']})" for r in missed]
    lines += [f"  Chặn nhưng xếp sai nhóm: {r['domain']} -> {r['category']} (tập thử ghi {r['group']})" for r in wrong_group]
    lines.append(f"Chặn nhầm miền giáo dục: {len(false_blocks)}/{len(edu)} (đề: 0)")
    lines += [f"  Nhầm: {r['domain']} (luật {r['rule']}, nhóm {r['category']})" for r in false_blocks]
    lines += [f"  Chưa kết luận được: {r['domain']} (DNS thật trả RCODE {r['upstream_rcode']})" for r in edu_unchecked]
    lines += [
        f"Miền giáo dục đi qua SafeSearch: {', '.join(r['domain'] for r in edu if r['action'] == 'safesearch') or 'không có'}",
        f"Kết luận: {'ĐẠT' if ok else 'KHÔNG ĐẠT'}",
        "Tập thử do Trí và AI soạn trước khi chạy, không phải phụ lục chính thức của đề (chưa có file phụ lục).",
    ]
    text = "\n".join(lines)
    csv_path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nĐã lưu: {csv_path} và .txt cùng tên")


if __name__ == "__main__":
    main()
