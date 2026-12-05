"""Test M3 mục 2 và 4: chặn tên miền của các cách vượt chặn (DNS bảo mật DoH, web proxy, VPN).

Liên quan OSI: DoH là câu hỏi DNS gửi bên trong HTTPS (tầng 7, TLS tầng 6, TCP 443) nên proxy DNS
ở UDP 53 không thấy. Nhưng trước khi dùng DoH, trình duyệt phải hỏi DNS thường để biết địa chỉ IP của
máy chủ DoH (vd chrome.cloudflare-dns.com) -> proxy trả NXDOMAIN thì trình duyệt không nối được.
Giao thức: không có (test gọi thẳng hàm, không gửi gói).
Chạy: cd agent && python -m pytest test_bypass.py -v
"""

import json

import pytest

from agent_service import AGENT_DIR, Agent
from dns_proxy import DnsProxy, build_rules

LISTS = json.loads((AGENT_DIR / "blocked_domains.json").read_text("utf-8"))


def proxy_for(policy):
    proxy = DnsProxy()
    proxy.set_rules(*build_rules(policy, LISTS["categories"], LISTS["bypass"]["domains"]))
    return proxy


def test_bypass_list_is_not_a_seventh_group():
    """Đề: đúng 6 nhóm. Danh sách vượt chặn nằm ngoài, bố mẹ không bật/tắt theo nhóm được."""
    assert len(LISTS["categories"]) == 6 and "bypass" not in LISTS["categories"]


@pytest.mark.parametrize("domain", ["chrome.cloudflare-dns.com", "mozilla.cloudflare-dns.com", "dns.google",
                                    "dns.quad9.net", "use-application-dns.net", "www.croxyproxy.com",
                                    "nordvpn.com", "api.cloudflareclient.com"])
def test_bypass_domains_blocked_even_if_parent_blocks_no_group(domain):
    assert proxy_for({"blocked_categories": []}).decide(domain)[1] == "bypass"


@pytest.mark.parametrize("domain", ["www.google.com", "classroom.google.com", "translate.google.com",
                                    "www.cloudflare.com", "vi.wikipedia.org"])
def test_similar_google_and_cloudflare_names_still_work(domain):
    """dns.google không được khớp nhầm google.com; cloudflare-dns.com không khớp cloudflare.com."""
    assert proxy_for({"blocked_categories": []}).decide(domain) is None


def test_parent_can_allow_one_bypass_domain():
    proxy = proxy_for({"blocked_categories": [], "allowed_domains": ["dns.google"]})
    assert proxy.decide("dns.google") is None
    assert proxy.decide("chrome.cloudflare-dns.com")[1] == "bypass"


def test_child_sees_why_a_bypass_domain_is_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    agent = Agent()
    try:
        assert agent.dns.decide("chrome.cloudflare-dns.com")[1] == "bypass"  # agent thật nạp danh sách
        agent.on_domain_blocked("chrome.cloudflare-dns.com", "cloudflare-dns.com", "bypass")
        assert LISTS["bypass"]["label"] in agent.last_blocked["reason"]
    finally:
        agent.cache.close()
