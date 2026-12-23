"""Disposable M3 probes. Uses the real agent on isolated ports/data; no OS DNS changes."""
import contextlib
import hashlib
import http.client
import json
import os
import pathlib
import platform
import select
import shutil
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent
SOURCE = pathlib.Path(r"D:\BeDuyAI\repo\agent")
sys.path.insert(0, str(SOURCE))
os.environ["BEDUYAI_DATA_DIR"] = str(ROOT / "data")
(ROOT / "data").mkdir(exist_ok=True)
from agent_service import Agent
from app_monitor import AppMonitor
from dns_proxy import A, make_query
from measure_dns import ask

results = {"time": datetime.now().astimezone().isoformat(), "platform": platform.platform(),
           "source_commit": "7dc7274ee7f73cfeb8a6501527dd0f8c48348279",
           "mode": "real Agent DNS on isolated port, component AppMonitor; NOT Windows Service/child account",
           "cases": {}}


def record(case, value):
    results["cases"][str(case)] = value
    (ROOT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps({"case": case, **value}, ensure_ascii=False), flush=True)


def direct_dns(domain):
    query = make_query(os.urandom(2), domain, A)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(4)
        sock.sendto(query, ("8.8.8.8", 53))
        data, _ = sock.recvfrom(4096)
    return {"rcode": data[3] & 15, "answers": int.from_bytes(data[6:8], "big")}


class Tunnel(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline().decode("ascii", "replace").strip()
        while self.rfile.readline() not in (b"\r\n", b"\n", b""):
            pass
        method, target, _ = line.split(" ", 2)
        host, port = target.rsplit(":", 1)
        if method != "CONNECT" or host not in ("facebook.com", "www.facebook.com") or port != "443":
            self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        self.server.requests.append(line)
        with socket.create_connection((host, int(port)), timeout=8) as upstream:
            self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            self.wfile.flush()
            sockets = [self.connection, upstream]
            while True:
                ready, _, _ = select.select(sockets, [], [], 10)
                if not ready:
                    return
                for source in ready:
                    data = source.recv(32768)
                    if not data:
                        return
                    (upstream if source is self.connection else self.connection).sendall(data)


agent = Agent()
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:
    free.bind(("127.0.0.1", 0))
    agent.dns.port = free.getsockname()[1]
agent.dns.start()
proxy = ("127.0.0.1", agent.dns.port)
results["dns_proxy"] = list(proxy)
try:
    baseline = {}
    for name in ("facebook.com", "www.facebook.com", "wikipedia.org"):
        ms, rcode = ask(proxy, name)
        baseline[name] = {"rcode": rcode, "ms": ms}
    results["baseline"] = baseline
    assert baseline["facebook.com"]["rcode"] == baseline["www.facebook.com"]["rcode"] == 3, baseline
    assert baseline["wikipedia.org"]["rcode"] == 0, baseline
    print(json.dumps({"baseline": baseline}, ensure_ascii=False), flush=True)

    agent.dns.drain_queries()
    try:
        request = urllib.request.Request("https://cloudflare-dns.com/dns-query?name=facebook.com&type=A",
                                         headers={"Accept": "application/dns-json", "User-Agent": "BeDuyAI-M3-test"})
        with urllib.request.urlopen(request, timeout=15) as response:
            doh = json.load(response)
        queries = [q[1] for q in agent.dns.drain_queries()]
        answers = [a["data"] for a in doh.get("Answer", []) if a.get("type") == 1]
        assert doh["Status"] == 0 and answers and "facebook.com" not in queries
        record(2, {"status": "component_bypass_confirmed", "doh_status": doh["Status"], "answers": answers,
                   "agent_queries": queries, "limit": "DoH HTTP API, not a browser with OS DNS redirected"})
    except Exception as exc:
        record(2, {"status": "inconclusive", "error": repr(exc)})

    agent.dns.drain_queries()
    try:
        address = socket.gethostbyname("facebook.com")
        conn = http.client.HTTPConnection(address, 80, timeout=12)
        conn.request("GET", "/", headers={"User-Agent": "BeDuyAI-M3-test"})
        response = conn.getresponse()
        status, location = response.status, response.getheader("Location")
        response.read(512)
        conn.close()
        cert_error = None
        try:
            with socket.create_connection((address, 443), timeout=8) as raw:
                with ssl.create_default_context().wrap_socket(raw, server_hostname=address):
                    pass
        except ssl.SSLCertVerificationError as exc:
            cert_error = str(exc)
        record(3, {"status": "partial_no_page_access_proven", "ip": address, "http_status": status,
                   "location": location, "https_certificate_error": cert_error,
                   "agent_queries": [q[1] for q in agent.dns.drain_queries()],
                   "limit": "Direct IP HTTP/TLS; redirects not followed and certificate checks kept enabled"})
    except Exception as exc:
        record(3, {"status": "inconclusive", "error": repr(exc)})

    agent.dns.drain_queries()
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Tunnel)
    server.daemon_threads = True
    server.requests = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        import httpx
        with httpx.Client(proxy=f"http://127.0.0.1:{server.server_address[1]}", timeout=20,
                          follow_redirects=False, trust_env=False) as client:
            response = client.get("https://www.facebook.com/", headers={"User-Agent": "BeDuyAI-M3-test"})
        assert server.requests
        queries = [q[1] for q in agent.dns.drain_queries()]
        assert "www.facebook.com" not in queries
        record(4, {"status": "component_bypass_confirmed", "http_status": response.status_code,
                   "response_bytes": len(response.content), "connect_requests": server.requests,
                   "agent_queries": queries, "limit": "Local HTTP CONNECT proxy resolving upstream, not a VPN extension"})
    except Exception as exc:
        record(4, {"status": "inconclusive", "error": repr(exc), "connect_requests": server.requests})
    finally:
        server.shutdown()
        server.server_close()

    executable = ROOT / "hoc_bai_m3.exe"
    shutil.copy2(pathlib.Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE", executable)
    digest = hashlib.file_digest(open(executable, "rb"), "sha256").hexdigest()
    policy = {"blocked_apps": [{"name": "pinggame_m3.exe", "sha256": digest, "label": "M3 Ping"}]}
    child = subprocess.Popen([str(executable), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        monitor = AppMonitor()
        started = time.perf_counter()
        closed = []
        while child.poll() is None and time.perf_counter() - started < 15:
            found, _, _ = monitor.scan(policy)
            closed.extend(found)
            time.sleep(0.1)
        matching = [c for c in closed if c["name"].lower() == executable.name.lower()]
        elapsed = time.perf_counter() - started
        assert child.poll() is not None and matching and matching[0]["matched_by"] == "sha256" and matching[0]["renamed"]
        record(9, {"status": "renamed_real_process_blocked", "pid": child.pid, "closed": matching,
                   "seconds": elapsed, "limit": "Real process scanned by AppMonitor; not periodic service scan"})
    except Exception as exc:
        record(9, {"status": "inconclusive", "error": repr(exc), "closed": closed})
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)
finally:
    agent.dns.stop()
    agent.cache.close()
    (ROOT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf-8")
