"""Test: luật chặn mới phải có tác dụng nhanh, không bị cache DNS giữ lại.

Liên quan OSI: DNS (tầng 7) chạy trên UDP 53 (tầng 4). TTL là số giây máy hỏi được phép nhớ câu trả lời.
Chạy: cd agent && python -m pytest test_dns_ttl.py -v
"""

from dns_proxy import MAX_TTL, build_response, cap_ttl, encode_name, make_query, make_record, parse_answers, parse_question


def reply_with(*ttls):
    query = make_query(b"\x12\x34", "claude.ai", 1)
    end = parse_question(query)[2]
    records = [make_record(b"\xc0\x0c", 5, ttls[0], encode_name("a.example"))]
    records += [make_record(encode_name("a.example"), 1, ttl, bytes([192, 0, 2, i])) for i, ttl in enumerate(ttls[1:])]
    return build_response(query, end, records), end


def test_long_ttl_is_shortened_and_short_ttl_is_kept():
    packet, end = reply_with(3600, 300, 5)
    assert [ttl for _, ttl, _ in parse_answers(cap_ttl(packet), end)] == [MAX_TTL, MAX_TTL, 5]


def test_addresses_are_not_changed():
    packet, end = reply_with(3600, 300, 5)
    pick = lambda p: [(rtype, data) for rtype, _, data in parse_answers(p, end)]
    assert pick(cap_ttl(packet)) == pick(packet) and len(cap_ttl(packet)) == len(packet)


def test_broken_packet_is_passed_through():
    packet, _ = reply_with(3600, 300)
    assert cap_ttl(packet[:-9]) == packet[:-9]
    assert cap_ttl(b"\x00" * 5) == b"\x00" * 5
