"""DNS Proxy - Tầng Application (tầng 7 OSI), lắng nghe tại 127.0.0.1:53 và [::1]:53.

Giao thức: DNS qua UDP cổng 53.
  - Thông điệp DNS ("tên miền X có IP là gì?" và câu trả lời) thuộc tầng 7.
  - Thông điệp đó được bỏ vào gói UDP (tầng 4, cổng 53), rồi vào gói IP (tầng 3).
  - 127.0.0.1 (IPv4) và ::1 (IPv6) là địa chỉ loopback: gói tin không ra khỏi máy,
    DNS Client của Windows và proxy này nói chuyện với nhau ngay bên trong Windows.
Chức năng: chặn tên miền theo chính sách của phụ huynh, ép SafeSearch, ghi log mọi truy vấn.
  Trình duyệt -> DNS Client của Windows -> proxy này (127.0.0.1:53)
     -> miền bị chặn?          trả NXDOMAIN -> trình duyệt báo "không tìm thấy trang"
     -> Google/YouTube/Bing?   trả CNAME sang bản an toàn (SafeSearch)
     -> còn lại                chuyển nguyên gói tới DNS thật (8.8.8.8:53) rồi gửi lại câu trả lời

Các loại bản ghi (record) DNS cần nhớ:
  A        tên miền -> địa chỉ IPv4 (4 byte).   vd: wikipedia.org A 103.102.166.224
  AAAA     tên miền -> địa chỉ IPv6 (16 byte).  vd: wikipedia.org AAAA 2001:df2:e500:ed1a::1
  CNAME    "tên này là bí danh của tên kia".   vd: www.bing.com CNAME strict.bing.com
           -> máy hỏi sẽ dùng IP của tên kia.
  NXDOMAIN không phải bản ghi, mà là mã lỗi RCODE = 3 trong header: "tên miền không tồn tại".

Cấu trúc 1 gói DNS (RFC 1035):
  [ Header 12 byte ][ Question ][ Answer ][ Authority ][ Additional ]
  Header   = ID(2) FLAGS(2) QDCOUNT(2) ANCOUNT(2) NSCOUNT(2) ARCOUNT(2)
  Question = tên miền + QTYPE(2) + QCLASS(2)
  Mỗi bản ghi Answer = NAME + TYPE(2) + CLASS(2) + TTL(4) + RDLENGTH(2) + RDATA
  (TTL = số giây được phép lưu câu trả lời trong cache)

Vì sao DNS KHÔNG chặn được nội dung bên trong HTTPS?
  Trình duyệt hỏi DNS TRƯỚC khi kết nối, và chỉ hỏi TÊN MIỀN (vd youtube.com).
  Sau đó nó mở kết nối TCP tới IP nhận được, rồi TLS mã hóa toàn bộ dữ liệu ở tầng 6
  (Presentation). Đường dẫn (/watch?v=abc), nội dung trang nằm trong HTTP request
  ở tầng 7, đã bị mã hóa -> DNS proxy không bao giờ thấy.
  => Chỉ chặn được cả trang (cả tên miền), không chặn riêng 1 video hay 1 bài viết.
     SafeSearch làm được vì chính Google/YouTube/Bing lọc nội dung ở server của họ;
     proxy chỉ việc đưa trình duyệt tới đúng server "an toàn" bằng CNAME.
"""

import json
import logging
import socket
import socketserver
import struct
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("dns_proxy")
UPSTREAM_TIMEOUT = 3  # số giây chờ DNS thật trả lời
MAX_TTL = 30  # số giây tối đa Windows và trình duyệt được nhớ câu trả lời, để luật mới có tác dụng nhanh

A, CNAME, AAAA = 1, 5, 28
QTYPE_NAMES = {1: "A", 2: "NS", 5: "CNAME", 6: "SOA", 12: "PTR", 15: "MX", 16: "TXT",
               28: "AAAA", 33: "SRV", 64: "SVCB", 65: "HTTPS"}

# SafeSearch: tên miền của máy tìm kiếm -> tên miền bản "an toàn" do chính hãng cung cấp.
# Chỉ khớp ĐÚNG tên (không tính miền con) nên mail.google.com, drive.google.com không bị ảnh hưởng.
SAFESEARCH = {
    "www.google.com": "forcesafesearch.google.com",
    "www.google.com.vn": "forcesafesearch.google.com",
    "www.youtube.com": "restrict.youtube.com",
    "m.youtube.com": "restrict.youtube.com",
    "youtubei.googleapis.com": "restrict.youtube.com",
    "youtube.googleapis.com": "restrict.youtube.com",
    "www.youtube-nocookie.com": "restrict.youtube.com",
    "www.bing.com": "strict.bing.com",
}


# ---------- đọc / tạo gói DNS ----------
def parse_question(packet):
    """Đọc tên miền và loại bản ghi (QTYPE) trong phần Question.

    Tên miền được mã hóa thành các "label", vd www.google.com thành:
        3 'www' 6 'google' 3 'com' 0   (số đứng trước = độ dài label, 0 = hết tên)
    Trả về (domain, qtype, vị_trí_kết_thúc_phần_Question).
    Gói hỏng sẽ gây IndexError -> nơi gọi bỏ qua gói đó.
    """
    labels, i = [], 12  # bỏ qua 12 byte header
    while packet[i] != 0:
        length = packet[i]
        labels.append(packet[i + 1:i + 1 + length].decode("ascii", "replace"))
        i += 1 + length
    qtype = int.from_bytes(packet[i + 1:i + 3], "big")  # 1 = A (IPv4), 28 = AAAA (IPv6)
    return ".".join(labels).lower(), qtype, i + 5  # +1 byte 0, +2 QTYPE, +2 QCLASS


def encode_name(name):
    """'www.bing.com' -> 3 www 4 bing 3 com 0 (dạng label như trong gói DNS)."""
    return b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\x00"


def skip_name(packet, i):
    """Bỏ qua 1 tên miền trong gói, trả về vị trí ngay sau nó.

    Byte >= 0xC0 là "con trỏ nén" dài 2 byte: thay vì viết lại tên, trỏ về chỗ tên
    đó đã xuất hiện trước trong gói (giúp gói ngắn hơn).
    """
    while packet[i] != 0:
        if packet[i] >= 0xC0:
            return i + 2
        i += 1 + packet[i]
    return i + 1


def parse_answers(packet, question_end):
    """Đọc phần Answer của gói trả lời -> danh sách (type, ttl, rdata)."""
    answers, i = [], question_end
    for _ in range(int.from_bytes(packet[6:8], "big")):  # ANCOUNT = số bản ghi Answer
        i = skip_name(packet, i)
        rtype, _rclass, ttl, rdlength = struct.unpack(">HHIH", packet[i:i + 10])
        answers.append((rtype, ttl, packet[i + 10:i + 10 + rdlength]))
        i += 10 + rdlength
    return answers


def cap_ttl(packet, limit=MAX_TTL):
    """Hạ TTL trong phần Answer xuống tối đa `limit` giây.

    DNS thật hay cho nhớ 5 phút trở lên. Nếu để nguyên, bố mẹ vừa chặn một trang thì trẻ vẫn vào được
    tới khi hết hạn, vì máy dùng địa chỉ IP đã nhớ mà không hỏi lại proxy.
    """
    try:
        _, _, i = parse_question(packet)
        data = bytearray(packet)
        for _ in range(int.from_bytes(packet[6:8], "big")):
            i = skip_name(packet, i)
            _type, _class, ttl, rdlength = struct.unpack(">HHIH", packet[i:i + 10])
            data[i + 4:i + 8] = struct.pack(">I", min(ttl, limit))
            i += 10 + rdlength
        return bytes(data)
    except (IndexError, struct.error):
        return packet  # gói lạ -> chuyển nguyên, không làm hỏng thêm


def make_record(name_bytes, rtype, ttl, rdata):
    """1 bản ghi Answer. CLASS = 1 nghĩa là IN (Internet)."""
    return name_bytes + struct.pack(">HHIH", rtype, 1, ttl, len(rdata)) + rdata


def make_query(query_id, name, qtype):
    """Tạo gói query mới. FLAGS 0x0100: RD = 1, nhờ DNS thật tự đi hỏi giúp tới khi có kết quả."""
    return query_id + struct.pack(">HHHHH", 0x0100, 1, 0, 0, 0) + encode_name(name) + struct.pack(">HH", qtype, 1)


def build_response(packet, question_end, records=(), rcode=0):
    """Tạo gói trả lời cho query `packet`. rcode 0 = thành công, 3 = NXDOMAIN.

    Giữ nguyên ID của query để Windows ghép đúng câu trả lời với câu hỏi.
    FLAGS: QR=1 (đây là trả lời), giữ OPCODE và RD của query, RA=1, rồi RCODE.
    """
    query_flags = int.from_bytes(packet[2:4], "big")
    flags = 0x8000 | (query_flags & 0x7900) | 0x0080 | rcode
    header = packet[:2] + struct.pack(">HHHHH", flags, 1, len(records), 0, 0)
    return header + packet[12:question_end] + b"".join(records)


# Đuôi 2 phần như .com.vn, .edu.vn, .co.uk: tên miền cấp hai nằm ở 3 nhãn cuối
TWO_PART_SUFFIXES = {"com", "net", "org", "edu", "gov", "co", "ac"}


def second_level(domain):
    """Rút gọn về tên miền cấp hai (đề yêu cầu subject của sự kiện không phải tên đầy đủ / URL).

    www.youtube.com -> youtube.com, m.vnexpress.net -> vnexpress.net, thi.edu.vn -> thi.edu.vn
    shortcut: chỉ biết vài đuôi 2 phần phổ biến, không dùng danh sách Public Suffix đầy đủ;
    cần chính xác hơn thì thay bằng thư viện publicsuffix2.
    """
    parts = domain.rstrip(".").lower().split(".")
    n = 3 if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in TWO_PART_SUFFIXES else 2
    return ".".join(parts[-n:])


# ---------- luật chặn ----------
def match_domain(domain, rules):
    """Tìm luật khớp với domain hoặc một miền cha của nó (xử lý cả miền con).

    a.b.facebook.com -> thử lần lượt 'a.b.facebook.com', 'b.facebook.com',
    'facebook.com', 'com'. Trả về miền trong luật bị khớp, hoặc None.
    """
    parts = domain.rstrip(".").split(".")
    for i in range(len(parts)):
        candidate = ".".join(parts[i:])
        if candidate in rules:
            return candidate
    return None


def build_rules(policy, categories, bypass=()):
    """Policy của phụ huynh + blocked_domains.json -> (blocked {miền: nhóm}, allowed {miền}, rewrites).

    bypass: tên miền của cách vượt chặn (máy chủ DoH, web proxy, VPN), luôn chặn dù bố mẹ không chọn nhóm nào.
    """
    blocked = {domain: "bypass" for domain in bypass}
    for category in policy.get("blocked_categories", []):
        for domain in categories.get(category, {}).get("domains", []):
            blocked[domain] = category
    for domain in policy.get("extra_blocked_domains", []):
        blocked[domain.lower().strip(".")] = "custom"
    allowed = {d.lower().strip(".") for d in policy.get("allowed_domains", [])}
    rewrites = SAFESEARCH if policy.get("safesearch", True) else {}  # mặc định BẬT cho trẻ
    return blocked, allowed, rewrites


class DnsProxy:
    def __init__(self, upstream="8.8.8.8", port=53, on_blocked=None):
        self.upstream = (upstream, 53)  # DNS thật: địa chỉ IP + cổng UDP 53
        self.port = port
        self.on_blocked = on_blocked    # hàm gọi lại khi chặn: on_blocked(domain, rule, category)
        self.rules = ({}, set(), {})    # gán cả bộ 1 lần -> luồng khác không thấy nửa cũ nửa mới
        self.query_log = deque(maxlen=10000)  # (ts, domain, qtype, action), agent lấy ra ghi SQLite
        # Lệnh wipe_data tới giữa lúc 1 query đang xử lý (chờ DNS thật tới vài giây): _wipes tăng lên thì
        # query bắt đầu trước đó thuộc dữ liệu đã xóa, không được ghi lại nữa.
        self._wipes = 0
        self._log_lock = threading.Lock()        # chỉ giữ trong lúc sửa query_log: ghi SQLite không làm chậm DNS
        self.activity_lock = threading.RLock()   # agent giữ khi ghi hoặc xóa dữ liệu hoạt động (agent_service.py)
        self._servers = []

    def set_rules(self, blocked, allowed, rewrites):
        self.rules = (blocked, allowed, rewrites)

    def decide(self, domain):
        """Trả về (miền_trong_luật, nhóm) nếu bị chặn, None nếu cho phép."""
        blocked, allowed, _ = self.rules
        if match_domain(domain, allowed):
            return None  # phụ huynh cho phép riêng miền này -> ưu tiên hơn danh sách chặn
        rule = match_domain(domain, blocked)
        return (rule, blocked[rule]) if rule else None

    def handle(self, packet):
        """Xử lý 1 gói query, trả về gói response (bytes) hoặc None nếu bỏ qua."""
        try:
            domain, qtype, question_end = parse_question(packet)
        except IndexError:
            return None  # gói DNS hỏng -> bỏ
        wipes = self._wipes
        verdict = self.decide(domain)
        safe_target = self.rules[2].get(domain)
        if verdict:
            rule, category = verdict
            with self.activity_lock:
                if wipes == self._wipes:
                    log.info("CHẶN %s (luật %s, nhóm %s)", domain, rule, category)
                    if self.on_blocked:
                        self.on_blocked(domain, rule, category)
            action, reply = "block", build_response(packet, question_end, rcode=3)
        elif safe_target:
            action, reply = "safesearch", self.safesearch_reply(packet, qtype, question_end, safe_target)
        else:
            action, reply = "allow", self.forward(packet)
        # Chỉ thêm vào hàng chờ trong RAM (rất nhanh); agent ghi xuống SQLite theo lô mỗi giây
        row = (datetime.now(timezone.utc).isoformat(timespec="seconds"),
               domain, QTYPE_NAMES.get(qtype, str(qtype)), action)
        with self._log_lock:
            if wipes == self._wipes:
                self.query_log.append(row)
        return reply

    def safesearch_reply(self, packet, qtype, question_end, target):
        """Trả lời: <tên được hỏi> CNAME <target>, kèm IP của target (hỏi DNS thật).

        vd hỏi www.google.com A -> trả:
            www.google.com             CNAME  forcesafesearch.google.com
            forcesafesearch.google.com A      216.239.38.120
        b"\\xc0\\x0c" = con trỏ nén tới byte 12, nơi tên miền nằm trong phần Question.
        """
        records = [make_record(b"\xc0\x0c", CNAME, MAX_TTL, encode_name(target))]
        if qtype in (A, AAAA):
            reply = self.forward(make_query(packet[:2], target, qtype))
            if reply is None:
                return None
            try:
                _, _, end = parse_question(reply)
                records += [make_record(encode_name(target), rtype, ttl, rdata)
                            for rtype, ttl, rdata in parse_answers(reply, end) if rtype == qtype]
            except (IndexError, struct.error):
                return None  # DNS thật trả gói hỏng
        return build_response(packet, question_end, records)

    def forward(self, packet):
        """Chuyển gói query tới DNS thật rồi chờ trả lời.

        Đường đi khi gửi: DNS query (tầng 7) -> UDP tới cổng 53 (tầng 4)
          -> IP đích 8.8.8.8 (tầng 3) -> card mạng / Wi-Fi (tầng 2, 1) -> router -> Internet.
        Câu trả lời đi ngược lại các tầng đó. Mỗi query dùng 1 socket mới
        (cổng nguồn ngẫu nhiên) nên khó bị giả mạo câu trả lời hơn.
        """
        family = socket.AF_INET6 if ":" in self.upstream[0] else socket.AF_INET
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(UPSTREAM_TIMEOUT)
            try:
                sock.sendto(packet, self.upstream)
                data, sender = sock.recvfrom(4096)
            except OSError:
                return None  # DNS thật không trả lời / mất mạng -> Windows sẽ tự hỏi lại
        # Chỉ nhận trả lời đúng từ DNS thật và đúng ID của câu hỏi
        if sender[0] != self.upstream[0] or data[:2] != packet[:2]:
            return None
        return cap_ttl(data)

    def drain_queries(self):
        """Lấy hết các truy vấn đang chờ ghi log (agent gọi mỗi giây)."""
        items = []
        while self.query_log:
            items.append(self.query_log.popleft())
        return items

    def forget_queries(self):
        """wipe_data: bỏ truy vấn đang chờ ghi và truy vấn đang xử lý dở. Agent gọi khi đang giữ activity_lock."""
        with self._log_lock:
            self._wipes += 1
            self.query_log.clear()

    def start(self):
        """Mở 2 socket UDP: 127.0.0.1:53 (IPv4) và [::1]:53 (IPv6).

        Cần cả IPv6: nếu card mạng có DNS IPv6, Windows có thể hỏi qua IPv6 và đi vòng proxy.
        """
        for server_class, host in ((_UdpServer, "127.0.0.1"), (_UdpServer6, "::1")):
            try:
                server = server_class((host, self.port), _QueryHandler)
            except OSError as e:
                log.error("Không mở được DNS proxy tại [%s]:%s - %s", host, self.port, e)
                continue
            server.proxy = self
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self._servers.append(server)
            log.info("DNS proxy đang nghe UDP [%s]:%s", host, self.port)
        if not self._servers:
            raise OSError(f"Không mở được cổng UDP {self.port} (có chương trình khác đang dùng?)")

    def stop(self):
        for server in self._servers:
            server.shutdown()
            server.server_close()
        self._servers = []


class _QueryHandler(socketserver.BaseRequestHandler):
    def handle(self):
        packet, sock = self.request  # với UDP: request = (dữ liệu nhận được, socket để trả lời)
        reply = self.server.proxy.handle(packet)
        if reply:
            sock.sendto(reply, self.client_address)  # gửi trả về đúng IP + cổng của bên hỏi


class _UdpServer(socketserver.ThreadingUDPServer):
    daemon_threads = True  # mỗi gói được xử lý trong 1 luồng riêng: DNS thật chậm không chặn các query khác


class _UdpServer6(_UdpServer):
    address_family = socket.AF_INET6


if __name__ == "__main__":
    # Chạy thử riêng DNS proxy (chặn cả 6 nhóm, bật SafeSearch), mở 2 cửa sổ:
    #   python dns_proxy.py                       (mặc định cổng 53, có thể truyền cổng khác)
    #   nslookup facebook.com 127.0.0.1           -> Non-existent domain (bị chặn)
    #   nslookup wikipedia.org 127.0.0.1          -> có địa chỉ IP (được phép)
    #   nslookup www.google.com 127.0.0.1         -> Aliases: forcesafesearch.google.com (SafeSearch)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    lists = json.loads((Path(__file__).parent / "blocked_domains.json").read_text("utf-8"))
    categories = lists["categories"]
    proxy = DnsProxy(port=int(sys.argv[1]) if len(sys.argv) > 1 else 53)
    proxy.set_rules(*build_rules({"blocked_categories": list(categories)}, categories, lists["bypass"]["domains"]))
    proxy.start()
    while True:  # chạy mãi, Ctrl+C để dừng
        time.sleep(1)
