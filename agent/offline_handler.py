"""Offline Handler - Giữ agent chạy đúng khi mất mạng, gửi bù sự kiện khi có mạng lại.

Khi mất mạng = không có kết nối TCP tới server IP.
  Mọi request tới server đều phải mở kết nối TCP (tầng 4) tới IP:cổng của server (tầng 3).
  Không mở được kết nối -> agent coi là OFFLINE. Nguyên nhân có thể nằm ở bất kỳ tầng nào:
    - Rút dây mạng / mất Wi-Fi (tầng 1-2)
    - Sai IP, khác subnet mà không có router chuyển tiếp (tầng 3)
    - Server tắt nên không chương trình nào nghe ở cổng đó (tầng 4)
    - Không phân giải được tên server bằng DNS (tầng 7)
  Python báo tất cả trường hợp trên bằng lỗi URLError (một loại OSError).
  Ngược lại: server trả HTTP 401/500 nghĩa là kết nối TCP VẪN THÔNG, chỉ là server từ chối
  ở tầng 7 (lỗi HTTPError) -> vẫn tính là ONLINE.

Giao thức: HTTP/HTTPS.
  - POST /enroll        : ghép đôi lần đầu bằng mã 8 ký tự -> nhận cặp token thiết bị
  - POST /token/refresh : access token (15 phút) hết hạn -> đổi cặp token mới
  - GET  /agent/policy  : heartbeat (agent_service.py gọi qua hàm call() ở đây)
  - POST /agent/events  : gửi lô sự kiện. Thân request là JSON. Đóng gói: HTTP (tầng 7)
                          -> [TLS tầng 6 nếu https] -> TCP (tầng 4) -> IP (tầng 3).
  Đường /policy và /events (không có /agent) là của web bố mẹ, dùng cookie -> agent không gọi.

Nhóm chọn FAIL-CLOSED: có sự cố thì luật vẫn giữ nguyên, không bao giờ "mở toang".
  1. Mất kết nối server: vẫn dùng policy đã lưu trong SQLite (local_cache.py), vẫn chặn web/app,
     vẫn đếm giờ. Sự kiện xếp hàng trong bảng events, có mạng lại thì gửi bù.
  2. Chưa từng nhận policy (vừa cài, chưa có mạng): dùng policy mặc định 6-11 tuổi (chặt nhất).
  3. Agent bị tắt: Windows vẫn hỏi DNS ở 127.0.0.1 mà không ai trả lời -> không phân giải được
     tên miền nào -> không vào được web (không lọt). Windows tự bật lại service sau 5 giây.
  Đổi lại: lúc mất mạng, lệnh khẩn của bố mẹ (cộng giờ) không tới được -> trẻ phải chờ có mạng.

Chống trùng sự kiện:
  Mỗi sự kiện có event_id ngẫu nhiên (uuid4) tạo lúc ghi vào SQLite. Nếu server đã lưu lô sự kiện
  nhưng câu trả lời bị mất trên đường về (mạng đứt đúng lúc đó), agent không biết nên gửi lại
  -> server thấy event_id đã có thì bỏ qua. Gửi lại bao nhiêu lần cũng không bị đếm trùng.
"""

import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("agent.offline")
TIMEOUT = 10        # chờ server tối đa 10 giây
BATCH_SIZE = 100    # mỗi request gửi tối đa 100 sự kiện
MAX_BATCHES = 50    # mỗi lần gửi bù tối đa 50 lô (5000 sự kiện), phần còn lại để lần sau

class NotPairedError(Exception):
    """Chưa ghép đôi nên chưa có token thiết bị để gọi server."""


# Các lỗi có thể gặp khi gọi server: OSError (không có kết nối TCP, hoặc HTTPError),
# HTTPException (kết nối đứt giữa chừng), ValueError (server trả về không phải JSON),
# NotPairedError (chưa có token)
SERVER_ERRORS = (OSError, http.client.HTTPException, ValueError, NotPairedError)


def _error_body(error, limit=500):
    """Nội dung server trả kèm lỗi HTTP (vd chi tiết 422 của FastAPI), cắt ngắn để ghi log."""
    try:
        return error.read(limit).decode("utf-8", "replace")
    except Exception:
        return ""


class OfflineHandler:
    def __init__(self, cache, server_url, device_id, ssl_context):
        self.cache = cache
        self.server_url = server_url.rstrip("/")
        self.device_id = device_id
        self.ssl_context = ssl_context
        self.online = False
        self.server_date = None    # header Date của lần trả lời gần nhất, để đối chiếu giờ (đề M6)
        self.offline_since = None  # thời điểm (monotonic) bắt đầu mất kết nối, để ghi log
        self._unpaired_logged = False
        # Giữ từ lúc đọc lô sự kiện tới lúc gửi xong. wipe_data chờ khóa này: nếu không, agent báo "đã xóa"
        # rồi lô đọc từ trước mới tới server, dữ liệu vừa xóa sống lại ở đó.
        self.flush_lock = threading.Lock()

    # ---------- token thiết bị ----------
    def access_token(self):
        """Access token đang lưu ("" nếu chưa ghép đôi). websocket_client.py cũng dùng hàm này."""
        return (self.cache.get("device_tokens") or {}).get("access_token", "")

    def save_tokens(self, tokens):
        # Lưu CẢ HAI token: refresh token chỉ dùng được 1 lần, quên lưu cái mới là mất khả năng làm mới
        self.cache.set("device_tokens", {"access_token": tokens["access_token"],
                                         "refresh_token": tokens["refresh_token"]})
        self._unpaired_logged = False

    def enroll(self, code):
        """Ghép đôi lần đầu (chạy 1 lần lúc cài đặt).

        Request : POST /enroll  {"code": "K7M2QX4P", "device_id": "win-01"}
                  Không cần token: mã 8 ký tự bố mẹ tạo trên web chính là giấy phép
                  (sống 10 phút, dùng 1 lần) -> agent không cần biết mật khẩu bố mẹ.
        Response: {"access_token": ..., "refresh_token": ..., "access_expires_in_sec": 900}
        """
        tokens = self._send("POST", "/enroll", {"code": code.strip(), "device_id": self.device_id})
        # Máy có thể từng thuộc gia đình khác, policy đang giữ có số phiên bản cao hơn của gia đình mới.
        # Ghi trước token: có token là service (tiến trình khác) gửi nhịp tim được ngay.
        self.cache.set("just_paired", True)
        self.save_tokens(tokens)

    def refresh_tokens(self):
        """Access token chỉ sống 15 phút. Hết hạn thì đổi cặp mới.

        Request : POST /token/refresh  {"refresh_token": "..."}
        Response: cặp token mới (refresh token cũ bị server hủy ngay).
        Server trả 401 = refresh token hết hạn (30 ngày) hoặc máy đã bị bố mẹ gỡ -> phải ghép đôi lại.
        """
        old = self.cache.get("device_tokens") or {}
        try:
            tokens = self._send("POST", "/token/refresh", {"refresh_token": old.get("refresh_token", "")})
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.cache.set("device_tokens", None)
                log.error("Không làm mới được token -> phải ghép đôi lại (python agent_service.py pair <mã>)")
            raise
        self.save_tokens(tokens)
        log.info("Đã đổi access token mới")

    # ---------- gọi server ----------
    def call(self, method, path, body=None):
        """Gọi 1 đường /agent/... của server, kèm header Authorization: Bearer <access token>.

        Server trả 401 (access token hết hạn sau 15 phút) -> đổi token mới rồi gửi lại đúng 1 lần.
        Lỗi thì ném 1 trong SERVER_ERRORS.
        """
        if not self.access_token():
            if not self._unpaired_logged:
                log.warning("Máy chưa ghép đôi -> chưa gọi server được. Chạy: python agent_service.py pair <mã 8 ký tự>")
                self._unpaired_logged = True
            raise NotPairedError("máy chưa ghép đôi")
        try:
            return self._send(method, path, body, self.access_token())
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise
        self.refresh_tokens()
        return self._send(method, path, body, self.access_token())

    def _send(self, method, path, body=None, token=None):
        """Gửi 1 HTTP request tới server và trả về JSON server trả lời.

        Đồng thời cập nhật trạng thái online/offline.
        """
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"  # server biết máy nào đang gọi
        request = urllib.request.Request(self.server_url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.ssl_context) as response:
                raw = response.read()
                self.server_date = response.headers.get("Date")  # vd "Mon, 28 Dec 2026 03:50:00 GMT", server web nào cũng gửi
        except urllib.error.HTTPError:
            self._set_online(True, None)  # server có trả lời (vd 401, 500) -> TCP vẫn thông
            raise
        except (OSError, http.client.HTTPException) as e:
            self._set_online(False, e)    # không mở được / bị đứt kết nối TCP -> offline
            raise
        self._set_online(True, None)
        return json.loads(raw) if raw else {}

    def flush_events(self):
        """Gửi các sự kiện còn trong hàng đợi SQLite, mỗi lần 1 lô 100 cái, cũ nhất trước.

        Request : POST /agent/events   {"device_id": "win-01", "events": [{7 trường + event_id}, ...]}
        Response: 200 + JSON, vd {"received": 100, "stored": 98, "duplicate": 2}
        event_id nằm trong TỪNG sự kiện (không phải 1 mã cho cả lô): lô gửi lại có thể khác lô cũ
        (đã có thêm sự kiện mới), server phải nhận ra từng sự kiện đã lưu.
        Chỉ đánh dấu "đã gửi" SAU KHI server trả 200. Lỗi giữa chừng thì lô đó vẫn nằm
        trong hàng đợi, lần sau gửi lại (server bỏ bản trùng nhờ event_id).
        Riêng 422 (có sự kiện sai dạng): xem _send_batch, sự kiện sai bị loại, phần còn lại vẫn gửi.
        Trả về số sự kiện server đã nhận.
        """
        sent = 0
        for _ in range(MAX_BATCHES):
            with self.flush_lock:
                events = self.cache.pending_events(BATCH_SIZE)
                if not events:
                    break
                sent += self._send_batch(events)
        if sent:
            log.info("Đã gửi %d sự kiện lên server", sent)
        return sent

    def _send_batch(self, events):
        """Gửi 1 lô, trả về số sự kiện server đã nhận.

        Server lưu cả lô hoặc không lưu gì. Chỉ 1 sự kiện sai dạng là cả lô bị 422, và gửi lại
        y nguyên thì lần nào cũng 422 -> hàng đợi kẹt mãi, không sự kiện nào sau nó lên được server.
        Nên gặp 422 thì chia đôi lô, gửi từng nửa: nửa hợp lệ được lưu, nửa lỗi chia tiếp cho tới
        khi còn đúng 1 sự kiện sai -> đánh dấu "bị từ chối", không gửi lại (tài liệu server mục 7).
        1 sự kiện sai trong lô 100 tốn thêm khoảng 14 request, chỉ 1 lần.
        Lỗi khác (mất mạng, 5xx, 403) thì ném ra như cũ: phần chưa gửi vẫn nằm trong hàng đợi.
        """
        try:
            self.call("POST", "/agent/events", {"device_id": self.device_id, "events": events})
        except urllib.error.HTTPError as e:
            if e.code != 422:
                raise
            if len(events) > 1:
                mid = len(events) // 2
                return self._send_batch(events[:mid]) + self._send_batch(events[mid:])
            log.error("Server từ chối sự kiện %s (HTTP 422: %s) -> bỏ khỏi hàng đợi, không gửi lại",
                      json.dumps(events[0], ensure_ascii=False), _error_body(e))
            self.cache.mark_rejected([events[0]["event_id"]])
            return 0
        self.cache.mark_sent([e["event_id"] for e in events])
        return len(events)

    def _set_online(self, online, error):
        """Chỉ ghi log lúc đổi trạng thái (mất mạng 1 giờ không sinh ra 60 dòng log)."""
        if online and not self.online:
            lost = f" (sau {int(time.monotonic() - self.offline_since)} giây mất kết nối)" if self.offline_since else ""
            log.info("Đã kết nối server %s%s", self.server_url, lost)
            self.offline_since = None
        elif not online and (self.online or self.offline_since is None):
            log.warning("Không kết nối được server (%s) -> dùng policy đã lưu, sự kiện xếp hàng trong SQLite", error)
            self.offline_since = time.monotonic()
        self.online = online
