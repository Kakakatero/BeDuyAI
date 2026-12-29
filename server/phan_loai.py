"""Xếp một tên miền vào 6 nhóm phân loại của đề (F2): giáo dục, giải trí, mạng xã hội, trò chơi,
không phù hợp lứa tuổi, chưa phân loại.

Dùng chung bảng phân loại với agent: agent/blocked_domains.json. Mục "groups" ghi mỗi nhóm của đề gồm
những danh sách nào và chính sách mặc định cho trẻ 6-11 tuổi.
Không có file (chép riêng thư mục server) thì mọi tên miền là "chưa phân loại", server vẫn chạy.
"""

import json
from pathlib import Path

TABLE = Path(__file__).resolve().parent.parent / "agent" / "blocked_domains.json"
UNKNOWN = "Chưa phân loại"


def load_table(path=TABLE):
    """Trả về {tên miền: tên nhóm của đề}."""
    try:
        data = json.loads(path.read_text("utf-8"))
        lists = {**data["categories"], "education": data["education"]}
        return {d: g["label"] for g in data["groups"] for name in g["lists"] for d in lists[name]["domains"]}
    except (OSError, ValueError, KeyError):
        return {}


DOMAINS = load_table()


def group_label(domain):
    """Khớp tên miền hoặc một miền cha: m.youtube.com thuộc nhóm của youtube.com."""
    parts = domain.lower().strip(".").split(".")
    for i in range(len(parts)):
        label = DOMAINS.get(".".join(parts[i:]))
        if label:
            return label
    return UNKNOWN
