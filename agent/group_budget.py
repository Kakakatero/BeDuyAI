"""Group Budget - Ngân sách giờ theo nhóm ứng dụng, vd trò chơi 45 phút, học tập không giới hạn (đề F1, NÊN CÓ).

Liên quan OSI: file này KHÔNG gửi gói tin. Ngân sách nằm trong policy có chữ ký HMAC nhận qua nhịp tim HTTP(S).
Giao thức: không có.

Cách đếm: Tray UI báo mã tiến trình (pid) của cửa sổ đang ở trước mặt trẻ, app_monitor.py cho biết pid đó
thuộc nhóm nào. Mỗi nhóm một bộ đếm riêng, chạy độc lập với nhau và với tổng giờ trong ngày
(quota_manager.py): ứng dụng học tập không có giới hạn riêng nhưng vẫn tính vào tổng giờ.
Hết ngân sách nhóm nào thì đóng ứng dụng của nhóm đó, máy vẫn dùng được việc khác.
"""

import threading
import time

LABELS = {"study": "Học tập", "game": "Trò chơi", "fun": "Giải trí"}
WARN_AT = (300, 60)  # nhắc khi nhóm còn 5 phút, 1 phút
MAX_STEP = 5         # như quota_manager: máy ngủ/treo không bị tính oan
SAVE_EVERY = 30


def find_group(name, sha256, policy):
    """Trả về (nhóm, luật khớp) của ứng dụng, None nếu bố mẹ chưa xếp nó vào nhóm nào."""
    for budget in policy.get("app_budgets") or []:
        for rule in budget["apps"]:
            if (sha256 and (rule.get("sha256") or "").lower() == sha256) or rule["name"].lower() == name.lower():
                return budget["group"], rule
    return None


class GroupBudget:
    def __init__(self, cache):
        self.cache = cache
        saved = cache.get("group_counter", {})
        self.day = saved.get("day")
        self.used = dict(saved.get("used", {}))    # {nhóm: số giây đã dùng hôm nay}
        self.warned = {g: set(v) for g, v in saved.get("warned", {}).items()}
        self.over = frozenset()                    # nhóm đã hết ngân sách; luồng quét app đọc
        self._lock = threading.Lock()
        self._last_mono = None
        self._last_save = 0.0

    def tick(self, policy, active_groups, day, mono=None):
        """Gọi mỗi giây. active_groups: nhóm của ứng dụng trẻ đang dùng. day: ngày quota_manager đang đếm.

        Trả về [(nhóm, số giây còn lại)] cho mỗi mốc nhắc vừa chạm; 0 nghĩa là vừa hết ngân sách.
        """
        with self._lock:
            mono = time.monotonic() if mono is None else mono
            step = 0.0 if self._last_mono is None else min(max(mono - self._last_mono, 0.0), MAX_STEP)
            self._last_mono = mono
            if day and (self.day is None or day > self.day):  # lùi ngày thì không về 0, giống quota_manager
                self.day, self.used, self.warned = day, {}, {}
            notices, over = [], set()
            for budget in policy.get("app_budgets") or []:
                group = budget["group"]
                if group in active_groups:
                    self.used[group] = self.used.get(group, 0.0) + step
                if budget["minutes"] is None:
                    continue
                left = budget["minutes"] * 60 - self.used.get(group, 0.0)
                # bố mẹ tăng ngân sách -> bỏ mốc đã nhắc để lần sau nhắc lại
                warned = self.warned[group] = {t for t in self.warned.get(group, ()) if left <= t}
                crossed = [t for t in (*WARN_AT, 0) if left <= t and t not in warned]
                if crossed and self.used.get(group):  # hôm nay chưa dùng nhóm này thì chưa nhắc
                    warned.update(crossed)
                    notices.append((group, max(int(left), 0)))
                if left <= 0:
                    over.add(group)
            self.over = frozenset(over)
            if mono - self._last_save >= SAVE_EVERY:
                self._save()
                self._last_save = mono
            return notices

    def _save(self):
        self.cache.set("group_counter", {"day": self.day, "used": self.used,
                                         "warned": {g: sorted(v) for g, v in self.warned.items()}})

    def save(self):
        with self._lock:
            self._save()

    def status(self, policy):
        return [{"label": LABELS.get(b["group"], b["group"]), "used_sec": int(self.used.get(b["group"], 0)),
                 "limit_sec": None if b["minutes"] is None else b["minutes"] * 60}
                for b in policy.get("app_budgets") or []]
