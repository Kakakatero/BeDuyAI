"""Test TLS - agent chỉ nói chuyện với server có chứng chỉ do CA của nhóm cấp (đề F5: TLS 1.2+ và ghim chứng chỉ).

Liên quan OSI:
  TLS (tầng 6) bắt tay ngay sau khi mở TCP (tầng 4) tới IP:cổng của server (tầng 3),
  TRƯỚC byte HTTP/WebSocket đầu tiên (tầng 7). Chứng chỉ server sai thì bắt tay hỏng,
  nên mã ghép đôi và token không bao giờ rời khỏi máy.
Giao thức: TLS 1.2/1.3 trên TCP; HTTPS (urllib trong offline_handler.py) và WSS (websocket_client.py).

Mỗi test mở 1 server HTTPS giả ở 127.0.0.1 (loopback, gói tin không ra khỏi máy) với 1 chứng chỉ
trong test_tls_data/ (cách tạo: test_tls_data/make_certs.sh). ca_test.crt đóng vai ca.crt của nhóm.
Chạy: cd agent && python -m pytest test_tls.py -v
"""

import json
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from agent_service import AGENT_DIR, make_ssl_context
from local_cache import LocalCache
from offline_handler import SERVER_ERRORS, OfflineHandler
from websocket_client import WsClient, ws_url

DATA = AGENT_DIR / "test_tls_data"
TEST_CA = "test_tls_data/ca_test.crt"  # đường dẫn tương đối, giống server_ca_file trong config.json


class FakeServer(BaseHTTPRequestHandler):
    """Server giả: ghi lại đường dẫn của mọi request HTTP tới được nó, trả cặp token giả."""
    hits = []

    def do_POST(self):
        FakeServer.hits.append(self.path)
        body = json.dumps({"access_token": "a", "refresh_token": "r"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST  # WebSocket mở đầu bằng 1 request GET xin "Upgrade"

    def log_message(self, *args):
        pass


@pytest.fixture
def serve():
    """serve("good.pem") -> mở server HTTPS giả ở 127.0.0.1, trả về cổng (hệ điều hành tự chọn cổng trống)."""
    FakeServer.hits = []
    servers = []

    def start(pem):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeServer)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(DATA / pem)  # file .pem chứa cả chứng chỉ lẫn khóa của server giả
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server.server_address[1]

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def handshake(context, port):
    """Bắt tay TLS như agent: mở TCP tới 127.0.0.1:port rồi kiểm chứng chỉ theo IP trong server_url."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as tcp:
        with context.wrap_socket(tcp, server_hostname="127.0.0.1") as tls:
            return tls.version()


def test_accepts_server_signed_by_pinned_ca(serve, tmp_path):
    """Đối chứng: đúng CA, đúng IP, còn hạn -> bắt tay được và agent gửi được request ghép đôi."""
    context = make_ssl_context(TEST_CA)
    port = serve("good.pem")
    assert handshake(context, port) in ("TLSv1.2", "TLSv1.3")
    cache = LocalCache(tmp_path / "cache.db")
    OfflineHandler(cache, f"https://127.0.0.1:{port}", "win-test", context).enroll("K7M2QX4P")
    cache.close()
    assert FakeServer.hits == ["/enroll"]


@pytest.mark.parametrize("pem, reason", [
    ("rogue.pem", "unable to get local issuer certificate"),  # CA lạ ký: kẻ giả làm server (MITM)
    ("wrong_host.pem", "IP address mismatch"),                # đúng CA nhưng cấp cho máy khác
    ("expired.pem", "certificate has expired"),               # đúng CA, đúng IP nhưng hết hạn
])
def test_rejects_bad_certificate(serve, pem, reason):
    port = serve(pem)
    with pytest.raises(ssl.SSLCertVerificationError, match=reason):
        handshake(make_ssl_context(TEST_CA), port)


def test_fake_server_gets_no_pairing_code_or_token(serve, tmp_path):
    """Server giả (CA lạ) không nhận được byte HTTP nào: cả HTTPS lẫn WSS đều dừng ở bước bắt tay TLS."""
    context = make_ssl_context(TEST_CA)
    server_url = f"https://127.0.0.1:{serve('rogue.pem')}"
    cache = LocalCache(tmp_path / "cache.db")
    with pytest.raises(SERVER_ERRORS) as error:
        OfflineHandler(cache, server_url, "win-test", context).enroll("K7M2QX4P")  # HTTPS: mã ghép đôi
    cache.close()
    assert isinstance(error.value.reason, ssl.SSLCertVerificationError)
    ws = WsClient(ws_url(server_url, "win-test"), context, None, None, lambda: "token-khong-duoc-lo")
    with pytest.raises(ssl.SSLCertVerificationError):
        ws._connect()  # WSS: lệnh khẩn, header Authorization mang token
    assert FakeServer.hits == []


def test_shipped_config_trusts_only_group_ca(serve):
    """Cấu hình thật (config.json -> ca.crt của nhóm): chỉ tin đúng 1 CA, TLS >= 1.2,
    nên server có chứng chỉ do CA khác ký (ở đây là CA thử) cũng bị từ chối."""
    config = json.loads((AGENT_DIR / "config.json").read_text("utf-8"))
    context = make_ssl_context(config["server_ca_file"])
    [ca] = context.get_ca_certs()  # đúng 1 CA, không kèm CA công cộng nào của Windows
    assert dict(field[0] for field in ca["subject"])["commonName"] == "BeDuyAI Lab CA"
    assert context.minimum_version == ssl.TLSVersion.TLSv1_2
    with pytest.raises(ssl.SSLCertVerificationError, match="unable to get local issuer certificate"):
        handshake(context, serve("good.pem"))
