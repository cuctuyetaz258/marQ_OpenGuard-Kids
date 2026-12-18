"""Unit test TV2 — xử lý tên miền và bộ lọc tên miền (không cần mạng)."""

import csv
from pathlib import Path

from agent.filters.categories import CATEGORIES, default_db
from agent.filters.domain_filter import DomainFilter
from agent.filters.domains import normalize, registrable_domain, suffixes
from agent.filters.policy import FilterPolicy, default_policy

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "domains.csv"


def test_normalize_and_suffixes():
    assert normalize("  WWW.TikTok.com. ") == "www.tiktok.com"
    assert suffixes("a.b.example.com") == ["a.b.example.com", "b.example.com", "example.com", "com"]


def test_registrable_domain_keeps_only_second_level():
    assert registrable_domain("m.video.tiktok.com") == "tiktok.com"
    assert registrable_domain("portal.hcmus.edu.vn") == "hcmus.edu.vn"
    assert registrable_domain("example.com") == "example.com"


def test_category_table_has_200_entries_in_6_groups():
    counts = default_db().counts()
    assert set(counts) == set(CATEGORIES)
    assert sum(counts.values()) >= 200
    assert all(n > 0 for n in counts.values())


def test_subdomains_are_blocked_like_parent():
    f = DomainFilter(default_policy())
    for d in ["tiktok.com", "www.tiktok.com", "a.b.c.tiktok.com"]:
        dec = f.decide(d)
        assert dec.blocked and dec.category == "social" and dec.subject == "tiktok.com"


def test_education_allowed_and_block_reason_present():
    f = DomainFilter(default_policy())
    assert f.decide("khanacademy.org").action == "allow"
    dec = f.decide("roblox.com")
    assert dec.blocked and "Trò chơi" in dec.reason and dec.rule_owner


def test_exempt_list_cannot_be_overridden_by_parent():
    p = FilterPolicy.from_dict({"set_by": "Bố", "blocked_domains": ["tongdai111.vn", "hcmus.edu.vn"]})
    f = DomainFilter(p)
    assert f.decide("tongdai111.vn").action == "allow"
    assert f.decide("portal.hcmus.edu.vn").rule == "exempt"


def test_parent_rules_override_categories():
    p = FilterPolicy.from_dict({"set_by": "Mẹ", "allowed_domains": ["chess.com"],
                                "blocked_domains": ["vnexpress.net"]})
    f = DomainFilter(p)
    assert f.decide("www.chess.com").action == "allow"
    dec = f.decide("vnexpress.net")
    assert dec.blocked and dec.rule == "parent_block" and dec.rule_owner == "Mẹ"


def test_adult_category_always_blocked_even_if_parent_allows_category():
    p = FilterPolicy.from_dict({"category_actions": {"adult": "allow"}})
    assert DomainFilter(p).decide("khongphuhop-01.ogk.test").blocked


def test_safesearch_rewrites_only_exact_search_hosts():
    f = DomainFilter(default_policy())
    dec = f.decide("www.google.com")
    assert dec.action == "safesearch" and dec.target == "forcesafesearch.google.com"
    assert f.decide("mail.google.com").action == "allow"
    off = DomainFilter(FilterPolicy.from_dict({"safesearch": False}))
    assert off.decide("www.google.com").action == "allow"


def test_doh_endpoints_and_canary():
    f = DomainFilter(default_policy())
    assert f.decide("dns.google").blocked
    assert f.decide("mozilla.cloudflare-dns.com").blocked
    assert f.decide("use-application-dns.net").action == "nxdomain"


def test_server_host_never_blocked():
    p = FilterPolicy.from_dict({"server_host": "ogk.example.com",
                                "blocked_domains": ["example.com"]})
    assert DomainFilter(p).decide("api.ogk.example.com").action == "allow"


def test_fixture_meets_acceptance_criteria():
    """Tiêu chí đề: chặn >= 95% của 50 miền, 0 chặn nhầm trên 20 miền giáo dục."""
    f = DomainFilter(default_policy())
    rows = list(csv.DictReader(open(FIXTURE, encoding="utf-8")))
    must_block = [r for r in rows if r["expected_action"] == "block"]
    edu = [r for r in rows if r["group"] == "education"]
    assert len(must_block) == 50 and len(edu) == 20
    blocked = sum(f.decide(r["domain"]).blocked for r in must_block)
    false_pos = sum(f.decide(r["domain"]).blocked for r in edu)
    assert blocked >= 48
    assert false_pos == 0


def test_vpn_and_proxy_sites_blocked_as_bypass_tools():
    from agent.filters.domain_filter import SYSTEM_OWNER
    f = DomainFilter(default_policy())
    for d in ["www.protonvpn.com", "downloads.cloudflareclient.com", "croxyproxy.com"]:
        dec = f.decide(d)
        assert dec.blocked and dec.rule == "bypass_tool" and dec.rule_owner == SYSTEM_OWNER
        assert "vượt rào" in dec.reason
        assert dec.category_label == "Công cụ vượt rào"
    # Không chặn nhầm dịch vụ dùng chung của cùng công ty
    for d in ["proton.me", "cloudflare.com", "www.cloudflare.com"]:
        assert not f.decide(d).blocked


def test_parent_can_allow_vpn_site_and_flag_turns_it_off():
    p = default_policy()
    p.allowed_domains = ["protonvpn.com"]
    assert not DomainFilter(p).decide("protonvpn.com").blocked
    p2 = default_policy()
    p2.block_doh = False
    assert not DomainFilter(p2).decide("protonvpn.com").blocked
