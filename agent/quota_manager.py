"""Quota Manager - Đếm thời gian dùng máy của trẻ (không đi qua mạng).

Liên quan OSI: file này KHÔNG gửi gói tin. Kết quả của nó (nhắc giờ, khóa máy)
được agent_service.py ghi thành sự kiện rồi gửi lên server bằng HTTP (tầng 7).
Lệnh khẩn của bố mẹ (khóa ngay, cộng giờ) tới qua WebSocket (websocket_client.py)
rồi gọi lock_now() / add_time() ở đây.
Giao thức: không có.

Vì sao dùng time.monotonic() mà không dùng giờ hệ thống?
  - Giờ hệ thống (đồng hồ góc màn hình) trẻ có thể chỉnh lùi/tiến.
  - monotonic() giống đồng hồ bấm giờ: chỉ tăng, đổi giờ hệ thống không ảnh hưởng.
  -> Dùng monotonic để ĐO KHOẢNG thời gian đã dùng.
  -> Cần biết "hôm nay ngày nào, thứ mấy" (chọn hạn mức ngày thường/cuối tuần, tra lịch)
     thì lấy giờ server, xem ServerClock. Chưa nối được server mới dùng giờ hệ thống.
"""

import threading
import time
from datetime import date, datetime, timedelta, timezone

WARN_AT = (600, 300, 60)  # nhắc khi còn 10 phút, 5 phút, 1 phút (đơn vị giây)
GRACE_SEC = 60            # hết quota -> ân hạn 60 giây rồi mới khóa
MAX_STEP = 5              # mỗi lần tick cộng tối đa 5 giây: máy ngủ/treo không bị tính oan
SAVE_EVERY = 30           # lưu bộ đếm xuống SQLite mỗi 30 giây: mất điện chỉ mất tối đa 30 giây
# Múi giờ Việt Nam cố định, giống REPORT_TZ của server. Không theo múi giờ Windows: tài khoản thường
# cũng đổi được múi giờ, đặt sang UTC+14 là ngày mới tới sớm 7 tiếng.
VN_TZ = timezone(timedelta(hours=7))


class ServerClock:
    """Giờ dùng cho quota và lịch: giờ server lần nối gần nhất + thời gian monotonic đã trôi qua.

    Đổi giờ Windows không ảnh hưởng, vì monotonic không chạy theo giờ hệ thống.
    Từ lúc khởi động chưa nối được server lần nào thì đành dùng giờ hệ thống.
    mono: chỉ truyền vào khi viết test.
    """

    def __init__(self):
        self._anchor = None  # (giờ UTC của server, monotonic lúc nhận)

    def sync(self, server_utc, mono=None):
        self._anchor = (server_utc, time.monotonic() if mono is None else mono)

    def now(self, mono=None):
        anchor = self._anchor  # đọc 1 lần: luồng heartbeat có thể thay mốc bất cứ lúc nào
        if anchor is None:
            utc = datetime.now(timezone.utc)
        else:
            utc = anchor[0] + timedelta(seconds=(time.monotonic() if mono is None else mono) - anchor[1])
        return utc.astimezone(VN_TZ).replace(tzinfo=None)


def in_schedule(policy, now):
    """Lịch 7 x 48 ô: mỗi ngày 48 ô, mỗi ô 30 phút. '1' = được dùng, '0' = khóa.

    policy["schedule"] = 7 chuỗi (Thứ 2 -> Chủ nhật), mỗi chuỗi dài 48 ký tự.
    Không có lịch (None) = luôn được dùng.
    """
    schedule = policy.get("schedule")
    if not schedule:
        return True
    return schedule[now.weekday()][now.hour * 2 + now.minute // 30] == "1"


class QuotaManager:
    def __init__(self, cache):
        self.cache = cache
        # Khôi phục bộ đếm đã lưu -> khởi động lại máy KHÔNG được thêm giờ
        self._load(cache.get("quota_counter", {}))
        # tick() chạy ở luồng chính, lệnh khẩn tới từ luồng WebSocket -> khóa để không ghi đè nhau
        self._lock = threading.Lock()
        self.state, self.reason, self.limit = "ok", "", 0
        self._last_mono = None
        self._last_save = 0.0

    def _load(self, saved):
        self.day = saved.get("day")                # ngày đang đếm, vd "2026-11-12"
        self.used = saved.get("used", 0.0)         # số giây đã dùng trong ngày
        self.grace_used = saved.get("grace_used", 0.0)
        self.warned = set(saved.get("warned", []))  # các mốc nhắc đã báo hôm nay
        self.bonus = saved.get("bonus", 0)              # số giây bố mẹ cho thêm hôm nay (lệnh add_time)
        self.parent_lock = saved.get("parent_lock", False)  # bố mẹ bấm "khóa ngay" (lệnh lock_now)

    def _start_day(self, now):
        """Sang ngày mới thì bộ đếm về 0. Gọi khi đang giữ self._lock."""
        today = now.date().isoformat()
        # Chỉ sang ngày mới khi ngày TIẾN lên. Lùi đồng hồ về hôm qua -> không reset -> không thêm giờ.
        if self.day is None or today > self.day:
            self.day, self.used, self.grace_used, self.warned = today, 0.0, 0.0, set()
            self.bonus, self.parent_lock = 0, False  # giờ thêm và lệnh khóa của bố mẹ chỉ có hiệu lực trong ngày

    def tick(self, policy, active=True, now=None, mono=None):
        """Gọi mỗi giây. Trả về danh sách sự kiện mới dạng (type, subject, duration_sec).

        active = trẻ đang thật sự dùng máy (không idle quá 5 phút).
        now: giờ Việt Nam (agent truyền ServerClock.now()). mono: chỉ truyền vào khi viết test.
        """
        with self._lock:
            return self._tick(policy, active, now, mono)

    def _tick(self, policy, active, now, mono):
        now = now or ServerClock().now()
        mono = time.monotonic() if mono is None else mono
        # Thời gian thật đã trôi qua kể từ lần tick trước (không âm, không quá MAX_STEP)
        step = 0.0 if self._last_mono is None else min(max(mono - self._last_mono, 0.0), MAX_STEP)
        self._last_mono = mono

        self._start_day(now)
        quota = policy["quota_minutes"]
        # Thứ của ngày ĐANG ĐẾM, không phải của `now`: lùi đồng hồ từ thứ 2 về Chủ nhật không được hạn mức cuối tuần
        weekend = date.fromisoformat(self.day).weekday() >= 5
        self.limit = quota["weekend" if weekend else "weekday"] * 60 + self.bonus
        old_state = self.state
        events = []

        if self.parent_lock:
            # Bố mẹ khóa từ xa: khóa ngay, không đếm giờ, tới khi được cộng giờ hoặc sang ngày mới
            self.state, self.reason = "locked", "parent"
        elif not in_schedule(policy, now):
            # Ngoài lịch: khóa ngay, không ân hạn, không đếm giờ
            self.state, self.reason = "locked", "schedule"
        else:
            # Số giây của nhịp này tính vào ân hạn: cả nhịp nếu đã hết quota từ nhịp trước. Nhịp vừa chạm mốc
            # hết quota thì chỉ phần vượt mốc, phần trước mốc đã tính vào quota rồi, không tính 2 lần.
            over = step if self.reason == "quota" else 0.0
            if active and self.used < self.limit:
                over = max(self.used + step - self.limit, 0.0)
                self.used = min(self.used + step, self.limit)
            remaining = self.limit - self.used  # có thể âm nếu phụ huynh vừa giảm hạn mức
            if remaining > 0:
                self.grace_used = 0.0
                self.state = "warning" if remaining <= WARN_AT[0] else "ok"
                self.reason = ""
                # Phụ huynh cộng thêm giờ -> bỏ các mốc đã nhắc để lần sau nhắc lại
                self.warned = {t for t in self.warned if remaining <= t}
                crossed = [t for t in WARN_AT if remaining <= t and t not in self.warned]
                if crossed:
                    self.warned.update(crossed)
                    events.append(("quota_warning", "quota", int(remaining)))
            else:
                # Hết giờ: ân hạn tính theo thời gian thật, kể cả khi trẻ không chạm máy
                self.grace_used += over
                self.reason = "quota"
                self.state = "grace" if self.grace_used < GRACE_SEC else "locked"

        if self.state == "locked" and old_state != "locked":
            events.append(("locked", self.reason, int(self.used)))
        if mono - self._last_save >= SAVE_EVERY:
            self._save()
            self._last_save = mono
        return events

    def _counter(self):
        return {
            "day": self.day,
            "used": self.used,
            "grace_used": self.grace_used,
            "warned": sorted(self.warned),
            "bonus": self.bonus,
            "parent_lock": self.parent_lock,
        }

    def _save(self, also_save=None):
        self.cache.set_many({"quota_counter": self._counter(), **(also_save or {})})

    def save(self):
        with self._lock:
            self._save()

    def usage(self):
        """(ngày đang đếm, số giây đã dùng) lấy cùng 1 lúc, không lẫn số giây hôm qua với ngày hôm nay."""
        with self._lock:
            return self.day, self.used

    # ---------- lệnh khẩn của bố mẹ ----------
    def _command(self, change, now, also_save):
        """Áp dụng 1 lệnh rồi lưu ngay xuống SQLite (khởi động lại máy vẫn còn hiệu lực).

        now: giờ Việt Nam (agent truyền ServerClock.now()), test bỏ trống thì giữ ngày đang đếm. Phải sang
          ngày mới TRƯỚC khi áp dụng: lệnh tới trước tick() đầu tiên trong ngày mà để tick() sang ngày thì mất lệnh.
        also_save: khóa kv ghi cùng giao dịch với bộ đếm (danh sách lệnh đã làm). Ghi riêng thì agent chết
          giữa 2 lần ghi là server gửi lại lệnh và giờ được cộng 2 lần.
        """
        with self._lock:
            before, reason = self._counter(), self.reason
            if now:
                self._start_day(now)
            change()
            try:
                self._save(also_save)
            except Exception:
                # không ghi được ổ đĩa -> agent báo "failed", nên bộ đếm phải như chưa có lệnh
                self._load(before)
                self.reason = reason
                raise

    def lock_now(self, now=None, also_save=None):
        def change():
            self.parent_lock = True

        self._command(change, now, also_save)

    def add_time(self, seconds, now=None, also_save=None):
        """Cộng thêm giờ cho hôm nay; đang bị bố mẹ khóa hoặc đang ân hạn thì mở lại."""
        def change():
            self.bonus += seconds
            self.parent_lock = False
            self.grace_used = 0.0
            self.reason = ""  # vẫn hết giờ thì ân hạn bắt đầu lại từ nhịp kế tiếp, đủ 60 giây

        self._command(change, now, also_save)

    def status(self):
        return {
            "state": self.state,      # ok | warning | grace | locked
            "reason": self.reason,    # "" | quota | schedule | parent
            "limit_sec": self.limit,
            "used_sec": int(self.used),
            "remaining_sec": int(max(self.limit - self.used, 0)),
            "grace_left_sec": int(max(GRACE_SEC - self.grace_used, 0)),
        }
