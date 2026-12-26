"""Unit test TV2 — gói tin DNS và DNS proxy (giả lập upstream, không cần Internet)."""

import struct

from agent.filters import dns_message as dm
from agent.filters.dns_proxy import DNSProxy
from agent.filters.notices import EVENT_FIELDS
from agent.filters.policy import default_policy


def fake_upstream_reply(query: bytes, ip: str = "93.184.216.34") -> bytes:
    q = dm.parse_question(query)
    return dm.build_response(query, dm.RCODE_NOERROR, [dm.a_record(q.name, ip, 60)])


def make_proxy(**kw):
    notices, events = [], []
    p = DNSProxy(default_policy(), port=0, upstreams=["192.0.2.1"],
                 notice_sink=notices.append, event_sink=events.append, **kw)
    p.forward = lambda query, via_tcp=False, raw=False: fake_upstream_reply(query)
    return p, notices, events


def test_query_roundtrip_and_name_compression():
    q = dm.build_query("www.Example.com", dm.QTYPE_AAAA, query_id=0x1234)
    parsed = dm.parse_question(q)
    assert (parsed.name, parsed.qtype) == ("www.example.com", dm.QTYPE_AAAA)
    # Bản ghi dùng con trỏ nén 0xC00C trỏ về tên trong phần câu hỏi
    answer = b"\xc0\x0c" + struct.pack("!HHIH", dm.QTYPE_A, 1, 30, 4) + bytes([1, 2, 3, 4])
    reply = bytearray(dm.build_response(q))
    reply[6:8] = struct.pack("!H", 1)
    recs = dm.parse_answers(bytes(reply) + answer)
    assert recs[0].name == "www.example.com" and recs[0].value == "1.2.3.4"


def test_blocked_domain_gets_null_ip_and_notice():
    p, notices, events = make_proxy()
    for qtype, expected in ((dm.QTYPE_A, "0.0.0.0"), (dm.QTYPE_AAAA, "::")):
        reply = p.handle(dm.build_query("www.tiktok.com", qtype))
        assert dm.parse_answers(reply)[0].value == expected
    assert len(notices) == 1, "chống spam: cùng một trang chỉ báo 1 lần"
    assert notices[0].subject == "tiktok.com" and notices[0].reason
    assert events[0]["type"] == "blocked_domain"
    assert tuple(events[0].keys()) == EVENT_FIELDS


def test_allowed_domain_is_forwarded_unchanged():
    p, notices, events = make_proxy()
    q = dm.build_query("khanacademy.org", dm.QTYPE_A, query_id=777)
    reply = p.handle(q)
    assert reply[:2] == q[:2]
    assert dm.parse_answers(reply)[0].value == "93.184.216.34"
    assert not notices and events[0]["type"] == "domain_query"


def test_safesearch_answer_has_cname_then_ip():
    p, _, _ = make_proxy()
    reply = p.handle(dm.build_query("www.google.com", dm.QTYPE_A))
    recs = dm.parse_answers(reply)
    assert recs[0].rtype == dm.QTYPE_CNAME and recs[0].value == "forcesafesearch.google.com"
    assert recs[1].name == "forcesafesearch.google.com" and recs[1].rtype == dm.QTYPE_A
    # Bản ghi HTTPS bị trả rỗng để trình duyệt không né được SafeSearch
    assert dm.parse_answers(p.handle(dm.build_query("www.google.com", dm.QTYPE_HTTPS))) == []


def test_canary_nxdomain_and_malformed_packet():
    p, notices, _ = make_proxy()
    reply = p.handle(dm.build_query("use-application-dns.net"))
    assert dm.get_rcode(reply) == dm.RCODE_NXDOMAIN
    assert not notices, "không làm phiền trẻ vì truy vấn nền của trình duyệt"
    bad = struct.pack("!HHHHHH", 1, 0x0100, 1, 0, 0, 0) + b"\x05ab"
    assert dm.get_rcode(p.handle(bad)) == dm.RCODE_FORMERR


def test_running_proxy_picks_up_the_upstream_written_by_dns_enable(tmp_path, monkeypatch):
    """Bật bộ lọc khi service đang chạy: phải hỏi DNS gốc mới, không hỏi tiếp 1.1.1.1 đã bị chặn."""
    from agent.filters import dns_proxy
    saved = tmp_path / "upstream_dns.txt"
    monkeypatch.setattr(dns_proxy, "UPSTREAM_FILE", saved)
    monkeypatch.setattr(dns_proxy, "load_upstreams", lambda path=saved, _f=dns_proxy.load_upstreams: _f(path))
    asked = []
    p = DNSProxy(default_policy(), port=0)
    p._ask_udp = lambda server, query: asked.append(server) or fake_upstream_reply(query)
    query = dm.build_query("example.com", dm.QTYPE_A)
    p.forward(query)
    saved.write_text("192.0.2.53\n192.0.2.54", encoding="utf-8")
    p.forward(query)
    p.forward(query)
    assert asked == ["1.1.1.1", "192.0.2.53", "192.0.2.53"]
