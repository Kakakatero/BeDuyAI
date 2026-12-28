"""Local Cache - Bộ nhớ đệm cục bộ bằng SQLite (không đi qua mạng).

Liên quan OSI: file này KHÔNG gửi gói tin nào. Nó tồn tại vì mạng có thể đứt:
  - Khi không có kết nối TCP tới IP của server, agent vẫn cần policy để chặn
    -> đọc bản policy đã lưu ở đây.
  - Sự kiện (event) sinh ra lúc mất mạng được xếp hàng ở đây, khi có mạng lại
    mới gửi lên server bằng HTTP POST (tầng 7) -> làm ở offline_handler.py.
Giao thức: không có (chỉ đọc/ghi file SQLite trên ổ đĩa).

Ba bảng:
  kv      : lưu cặp khóa -> giá trị JSON (policy hiện tại, bộ đếm quota, token thiết bị...)
  events  : hàng đợi sự kiện, event_id là PRIMARY KEY nên KHÔNG thể trùng.
            Cột sent: 0 = chưa gửi, 1 = server đã nhận,
            2 = server từ chối vì sai dạng (HTTP 422): giữ lại để xem lỗi, không gửi lại.
  dns_log : mọi truy vấn DNS đi qua proxy (thời điểm, tên miền, loại bản ghi, quyết định).
Dữ liệu cũ hơn 90 ngày tự xóa (đề F3).
"""

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone

# 9 loại sự kiện đã chốt trong đề (F3). Không tự thêm loại mới.
EVENT_TYPES = {
    "app_start", "app_stop", "domain_query", "blocked_app", "blocked_domain",
    "quota_warning", "locked", "unlock_request", "override_granted",
}


class LocalCache:
    def __init__(self, db_path):
        # check_same_thread=False: service có nhiều luồng (DNS, heartbeat, đếm giờ)
        # cùng dùng 1 kết nối -> tự khóa bằng self._lock.
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._lock = threading.Lock()
        # Xóa = ghi đè bằng số 0: mặc định SQLite chỉ đánh dấu trang là trống, chữ cũ vẫn đọc được trong file
        self._db.execute("PRAGMA secure_delete = ON")
        with self._lock, self._db:
            self._db.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT)")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS events ("
                " event_id TEXT PRIMARY KEY, body TEXT NOT NULL, sent INTEGER DEFAULT 0)"
            )
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS dns_log (ts TEXT, domain TEXT, qtype TEXT, action TEXT)"
            )
            # Chỉ mục theo thời gian: xóa dữ liệu cũ / lọc theo ngày không phải đọc cả bảng
            self._db.execute("CREATE INDEX IF NOT EXISTS dns_log_ts ON dns_log (ts)")

    # ---------- kv: lưu policy, bộ đếm ----------
    def get(self, key, default=None):
        with self._lock:
            row = self._db.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.set_many({key: value})

    def set_many(self, values):
        """Ghi nhiều khóa trong 1 giao dịch: mất điện giữa chừng thì lưu hết hoặc không lưu gì."""
        with self._lock, self._db:  # "with self._db" = commit khi xong, rollback nếu lỗi
            self._put(values)

    def _put(self, values):
        self._db.executemany(
            "INSERT OR REPLACE INTO kv (key, value) VALUES (?, ?)",
            [(key, json.dumps(value, ensure_ascii=False)) for key, value in values.items()],
        )

    # ---------- events: hàng đợi sự kiện ----------
    def add_event(self, device_id, policy, event_type, subject, duration_sec=0, ts=None):
        """Tạo 1 sự kiện đúng 7 trường của đề + event_id để chống trùng.

        subject = tên ứng dụng hoặc tên miền (vd "facebook.com"), KHÔNG phải URL đầy đủ.
        ts = lúc việc đó xảy ra, bỏ trống là ngay bây giờ.
        """
        if event_type not in EVENT_TYPES:
            raise ValueError(f"Loại sự kiện không có trong đề: {event_type}")
        event = {
            "event_id": str(uuid.uuid4()),  # mã ngẫu nhiên duy nhất, server dùng để bỏ bản gửi lặp
            "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "device_id": device_id,
            "child_id": policy.get("child_id"),
            "type": event_type,
            "subject": subject,
            "duration_sec": int(duration_sec),
            # chốt với Trình: policy_id = policy_version dạng chuỗi, vd "3"
            "policy_id": str(policy.get("policy_version", 0)),
        }
        with self._lock, self._db:
            # INSERT OR IGNORE: nếu event_id đã có thì bỏ qua -> không bao giờ lưu trùng
            self._db.execute(
                "INSERT OR IGNORE INTO events (event_id, body) VALUES (?, ?)",
                (event["event_id"], json.dumps(event, ensure_ascii=False)),
            )
        return event

    def pending_events(self, limit=100):
        """Lấy tối đa `limit` sự kiện chưa gửi, cũ nhất trước."""
        with self._lock:
            rows = self._db.execute(
                "SELECT body FROM events WHERE sent = 0 ORDER BY rowid LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def mark_sent(self, event_ids):
        with self._lock, self._db:
            self._db.executemany(
                "UPDATE events SET sent = 1 WHERE event_id = ?", [(i,) for i in event_ids]
            )

    def mark_rejected(self, event_ids):
        """Server trả 422 cho sự kiện này (sai dạng) -> gửi lại cũng vô ích, bỏ khỏi hàng đợi.

        Không xóa ngay: giữ trong bảng (sent = 2) để xem lại vì sao sai, tự xóa sau 90 ngày.
        """
        with self._lock, self._db:
            self._db.executemany(
                "UPDATE events SET sent = 2 WHERE event_id = ?", [(i,) for i in event_ids]
            )

    # ---------- dns_log ----------
    def add_dns_log(self, rows):
        """rows = [(ts, domain, qtype, action)]. Ghi cả lô trong 1 lần commit (nhanh hơn ghi từng dòng)."""
        if rows:
            with self._lock, self._db:
                self._db.executemany("INSERT INTO dns_log VALUES (?, ?, ?, ?)", rows)

    def prune(self, keep_days=90):
        """Xóa log DNS và sự kiện ĐÃ GỬI hoặc BỊ TỪ CHỐI cũ hơn keep_days ngày. Sự kiện chưa gửi thì giữ lại."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat(timespec="seconds")
        with self._lock, self._db:
            self._db.execute("DELETE FROM dns_log WHERE ts < ?", (cutoff,))
            self._db.execute(
                "DELETE FROM events WHERE sent IN (1, 2) AND json_extract(body, '$.ts') < ?", (cutoff,)
            )

    def wipe_activity(self, also_save=None):
        """Lệnh wipe_data của bố mẹ: xóa HẾT sự kiện (kể cả chưa gửi) và log DNS. Trả về (số sự kiện, số dòng DNS).

        Xóa cả sự kiện chưa gửi: nếu giữ, lúc có mạng lại agent gửi lên và dữ liệu cũ quay về server.
        Giữ bảng kv (policy, token, bộ đếm quota): xóa bộ đếm thì trẻ được dùng lại từ đầu ngày.
        also_save: khóa kv ghi cùng giao dịch (danh sách lệnh đã làm). Ghi riêng mà agent bị tắt ở giữa thì
          server gửi lại lệnh và agent xóa luôn hoạt động mới.
        """
        with self._lock, self._db:
            events = self._db.execute("DELETE FROM events").rowcount
            dns_rows = self._db.execute("DELETE FROM dns_log").rowcount
            self._put(also_save or {})
        return events, dns_rows

    def close(self):
        with self._lock:
            self._db.close()
