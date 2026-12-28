"""WebSocket Client - Nhận lệnh khẩn của bố mẹ (khóa ngay, cộng 15 phút) trong vài giây.

Vì sao cần WebSocket?
  HTTP là kiểu client hỏi - server trả lời: server KHÔNG tự gửi được gì nếu agent không hỏi.
  Heartbeat hỏi 60 giây/lần -> lệnh "khóa ngay" có thể phải chờ tới 60 giây.
  Đề F4 yêu cầu lệnh khẩn có hiệu lực trong 5 giây -> cần kênh để server CHỦ ĐỘNG đẩy (push) xuống.

WebSocket = kết nối TCP liên tục (tầng 4), upgrade từ HTTP (tầng 7), cho phép server push.
  1. Agent mở kết nối TCP tới IP:cổng server (giống HTTP thường). Nếu wss:// thì bắt tay TLS (tầng 6).
  2. Agent gửi 1 request HTTP đặc biệt xin "nâng cấp" (upgrade):
         GET /ws/agent?device_id=win-01 HTTP/1.1
         Upgrade: websocket
         Connection: Upgrade
         Sec-WebSocket-Key: <chuỗi ngẫu nhiên>
         Authorization: Bearer <token thiết bị>
  3. Server đồng ý bằng dòng trạng thái "HTTP/1.1 101 Switching Protocols".
  4. Từ đây hết là HTTP: vẫn đúng kết nối TCP đó nhưng hai bên gửi các "khung" (frame) tin nhắn
     bất cứ lúc nào, theo cả 2 chiều. Kết nối luôn mở -> server gửi lệnh là agent nhận ngay.
  Thư viện websocket-client lo bắt tay và đóng gói frame; file này lo nội dung tin nhắn.

Giữ kết nối sống:
  Router ở giữa có thể tự cắt kết nối im lặng quá lâu, và nếu dây mạng bị rút thì agent không
  tự biết. Vì vậy cứ 30 giây không có tin nhắn, agent gửi 1 frame "ping"; server phải trả "pong".
  Thêm 30 giây nữa vẫn không có gì -> coi như đứt, kết nối lại (chờ 5, 10, 20... tối đa 60 giây
  giữa các lần thử để không dội server liên tục).

Tin nhắn (JSON trong frame văn bản):
  Server -> agent: {"command": {"command_id": "c-17", "type": "lock_now"}, "signature": "<HMAC>"}
                   {"command": {"command_id": "c-18", "type": "add_time", "minutes": 15}, "signature": "<HMAC>"}
  Agent -> server: {"command_id": "c-17", "status": "processing", "detail": ""}          đang xử lý
                   {"command_id": "c-17", "status": "applied", "detail": "đã khóa máy"}  đã áp dụng
                   {"command_id": "c-17", "status": "failed", "detail": "<lý do>"}       thất bại
Giao thức: WebSocket (ws://, hoặc wss:// = WebSocket bên trong TLS) trên TCP.
"""

import json
import logging
from urllib.parse import quote

import websocket  # pip install websocket-client

log = logging.getLogger("agent.ws")
PING_SEC = 30
RETRY_MIN, RETRY_MAX = 5, 60


def ws_url(server_url, device_id):
    """http://IP:cổng -> ws://IP:cổng/ws/agent?device_id=...   (https -> wss)"""
    return f"{server_url.rstrip('/').replace('http', 'ws', 1)}/ws/agent?device_id={quote(device_id)}"


class WsClient:
    def __init__(self, url, ssl_context, on_command, stop_event, get_token, on_date=None):
        """on_command(message) -> chuỗi mô tả kết quả, hoặc ném lỗi nếu không áp dụng được.
        get_token() -> access token hiện tại (heartbeat tự đổi token mới mỗi 15 phút).
        on_date(header Date) -> đối chiếu giờ server trước khi nhận lệnh đầu tiên."""
        self.url = url
        self.get_token = get_token
        self.ssl_context = ssl_context
        self.on_command = on_command
        self.on_date = on_date
        self.stop_event = stop_event
        self.connected = False

    def run_forever(self):
        """Chạy trong 1 luồng riêng: kết nối -> nghe lệnh -> đứt thì chờ rồi kết nối lại."""
        delay = RETRY_MIN
        while not self.stop_event.is_set():
            ws = None
            try:
                ws = self._connect()
                delay = RETRY_MIN
                self._listen(ws)
            except (OSError, websocket.WebSocketException) as e:
                if delay == RETRY_MIN:  # chỉ ghi lần đầu, không ghi mỗi lần thử lại
                    log.warning("WebSocket không kết nối được / bị đứt: %.200s -> sẽ thử lại", e)
            except Exception:
                log.exception("Lỗi không mong đợi trong WebSocket")
            finally:
                self.connected = False
                if ws:
                    ws.close()
            if self.stop_event.wait(delay):
                return
            delay = min(delay * 2, RETRY_MAX)

    def _connect(self):
        # Bắt tay: TCP (tầng 4) -> [TLS (tầng 6) nếu wss://, dùng cùng cấu hình TLS 1.2+ / ghim
        # chứng chỉ với heartbeat] -> HTTP GET có "Upgrade: websocket" (tầng 7) -> chờ "101".
        ws = websocket.create_connection(
            self.url, timeout=10,
            header=[f"Authorization: Bearer {self.get_token()}"],
            sslopt={"context": self.ssl_context},
        )
        self.connected = True
        log.info("Đã mở WebSocket tới %s", self.url)
        # Server gửi bù lệnh ngay sau bắt tay, có thể trước cả nhịp tim đầu tiên. Lệnh khóa, cộng giờ tính
        # theo ngày nên phải biết giờ server trước: header "Date" của HTTP response 101 (tầng 7).
        if self.on_date:
            self.on_date(ws.getheaders().get("date"))
        return ws

    def _listen(self, ws):
        ws.settimeout(PING_SEC)
        waiting_pong = False
        while not self.stop_event.is_set():
            try:
                # Chờ frame tiếp theo. Thư viện tự trả "pong" khi server gửi "ping".
                opcode, frame = ws.recv_data_frame(control_frame=True)
            except websocket.WebSocketTimeoutException:
                if waiting_pong:
                    raise websocket.WebSocketTimeoutException("server không trả lời ping") from None
                ws.ping()  # 30 giây im lặng -> hỏi thử server còn đó không
                waiting_pong = True
                continue
            waiting_pong = False  # nhận được bất kỳ frame nào = kết nối còn sống
            if opcode == websocket.ABNF.OPCODE_CLOSE:
                log.info("Server đóng WebSocket")
                return
            if opcode == websocket.ABNF.OPCODE_TEXT:
                self._handle(ws, frame.data.decode("utf-8"))

    def _handle(self, ws, text):
        """Xử lý 1 lệnh: báo 'processing' -> làm -> báo 'applied' hoặc 'failed'."""
        try:
            message = json.loads(text)
            command_id = message["command"]["command_id"]
        except (ValueError, KeyError, TypeError):
            log.warning("Bỏ qua tin nhắn không đúng định dạng: %.100s", text)
            return
        self._reply(ws, command_id, "processing")
        try:
            detail = self.on_command(message)
        except Exception as e:
            log.warning("Lệnh %s thất bại: %s", command_id, e, exc_info=not isinstance(e, ValueError))
            self._reply(ws, command_id, "failed", str(e))
        else:
            log.info("Lệnh %s: %s", command_id, detail)
            self._reply(ws, command_id, "applied", detail)

    def _reply(self, ws, command_id, status, detail=""):
        ws.send(json.dumps({"command_id": command_id, "status": status, "detail": detail}, ensure_ascii=False))
