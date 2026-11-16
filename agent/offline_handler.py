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
  - GET  /policy  : heartbeat (agent_service.py gọi qua hàm call() ở đây)
  - POST /events  : gửi lô sự kiện. Thân request là JSON. Đóng gói: HTTP (tầng 7)
                    -> [TLS tầng 6 nếu https] -> TCP (tầng 4) -> IP (tầng 3).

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
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("agent.offline")
TIMEOUT = 10        # chờ server tối đa 10 giây
BATCH_SIZE = 100    # mỗi request gửi tối đa 100 sự kiện
MAX_BATCHES = 50    # mỗi lần gửi bù tối đa 50 lô (5000 sự kiện), phần còn lại để lần sau

# Các lỗi có thể gặp khi gọi server: OSError (không có kết nối TCP, hoặc HTTPError),
# HTTPException (kết nối đứt giữa chừng), ValueError (server trả về không phải JSON)
SERVER_ERRORS = (OSError, http.client.HTTPException, ValueError)


class OfflineHandler:
    def __init__(self, cache, server_url, device_id, ssl_context):
        self.cache = cache
        self.server_url = server_url.rstrip("/")
        self.device_id = device_id
        self.ssl_context = ssl_context
        self.online = False
        self.offline_since = None  # thời điểm (monotonic) bắt đầu mất kết nối, để ghi log

    def call(self, method, path, body=None):
        """Gửi 1 HTTP request tới server và trả về JSON server trả lời.

        Đồng thời cập nhật trạng thái online/offline. Lỗi thì ném 1 trong SERVER_ERRORS.
        Header Authorization: Bearer <token thiết bị> để server biết máy nào đang gọi.
        """
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.server_url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {os.environ.get('BEDUYAI_DEVICE_TOKEN', '')}",
            "Content-Type": "application/json; charset=utf-8",
        })
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.ssl_context) as response:
                raw = response.read()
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

        Request : POST /events   {"device_id": "win-01", "events": [{7 trường + event_id}, ...]}
        Response: 200 + JSON, vd {"accepted": 98, "duplicates": 2}
        Chỉ đánh dấu "đã gửi" SAU KHI server trả 200. Lỗi giữa chừng thì lô đó vẫn nằm
        trong hàng đợi, lần sau gửi lại (server bỏ bản trùng nhờ event_id).
        Trả về số sự kiện đã gửi.
        """
        sent = 0
        for _ in range(MAX_BATCHES):
            events = self.cache.pending_events(BATCH_SIZE)
            if not events:
                break
            self.call("POST", "/events", {"device_id": self.device_id, "events": events})
            self.cache.mark_sent([e["event_id"] for e in events])
            sent += len(events)
        if sent:
            log.info("Đã gửi %d sự kiện lên server", sent)
        return sent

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
