"""Yêu cầu của trẻ: không gửi trùng, hết hạn qua ngày, báo chặn nhầm thì mở chặn được (NT3)."""
import uuid

import pytest

from server.models import run
from server.routes.requests import unblock
from test_acceptance_sync import lab  # noqa: F401  (fixture dùng chung)


def ask(lab, kind="more_time"):
    return lab.desktop(request=kind, request_id=uuid.uuid4().hex)


def pending(lab):
    return [r for r in lab.report()["requests"] if r["state"] == "pending"]


def answer(lab, request, approved, **extra):
    return lab.web.post(f"/parent/requests/{request['id']}/respond", json={"approved": approved, **extra})


def block(lab, subject):
    with lab.agent.cache.transaction():
        lab.agent.cache.put("last_block", {"subject": subject})


def test_repeated_clicks_make_one_request(lab):
    for _ in range(4):
        ask(lab)                       # bấm liên tục khi chưa kịp gửi
    lab.agent.heartbeat()
    ask(lab)                           # bấm lại sau khi server đã nhận
    lab.agent.heartbeat()
    assert len(pending(lab)) == 1
    assert lab.queued() == []          # yêu cầu gộp không bị kẹt trong hàng đợi
    before = lab.desktop()["remaining"]
    assert answer(lab, pending(lab)[0], True).status_code == 200
    lab.agent.heartbeat()
    assert lab.desktop()["remaining"] - before == pytest.approx(900, abs=5)


def test_can_ask_again_after_an_answer(lab):
    ask(lab)
    lab.agent.heartbeat()
    first = pending(lab)[0]
    answer(lab, first, False)
    assert answer(lab, first, True).status_code == 409
    ask(lab)
    lab.agent.heartbeat()
    assert len(pending(lab)) == 1 and len(lab.report()["requests"]) == 2


def test_more_time_expires_at_midnight_but_block_report_does_not(lab):
    ask(lab)
    block(lab, "example.org")
    ask(lab, "wrong_block")
    lab.agent.heartbeat()
    with lab.app.state.db.transaction() as conn:
        run(conn, "UPDATE requests SET ts=ts-86400")
    states = {r["type"]: r["state"] for r in lab.report(7)["requests"]}
    assert states == {"more_time": "expired", "wrong_block": "pending"}
    old = next(r for r in lab.report(7)["requests"] if r["type"] == "more_time")
    assert answer(lab, old, True).status_code == 409
    lab.agent.heartbeat()
    assert not lab.agent.cache.get("usage", {}).get("bonus")   # không cộng giờ cho hôm nay


def test_different_wrong_blocks_are_separate(lab):
    for subject in ("example.org", "example.com", "example.org"):
        block(lab, subject)
        ask(lab, "wrong_block")
    lab.agent.heartbeat()
    assert sorted(r["subject"] for r in pending(lab)) == ["example.com", "example.org"]


def test_wrong_block_reports_the_item_shown_in_the_window(lab):
    block(lab, "example.com")          # bị chặn sau cùng
    for subject in ("example.org", "https://example.org/bai-hoc", 5):
        lab.desktop(request="wrong_block", request_id=uuid.uuid4().hex, subject=subject)
    lab.agent.heartbeat()
    # Đúng mục trong cửa sổ; giá trị sai dạng thì về mục bị chặn gần nhất
    assert sorted(r["subject"] for r in pending(lab)) == ["example.com", "example.org"]


@pytest.mark.parametrize("approved", [True, False])
def test_wrong_block_answer_changes_the_real_filter(lab, approved):
    from filters.domain_filter import DomainFilter
    lab.post(f"/parent/children/{lab.child}/policy", {"blocked_domains": ["example.org"], "reason": "Thử chặn"})
    lab.agent.heartbeat()
    assert DomainFilter(lab.agent.filter_policy()).decide("www.example.org").blocked
    block(lab, "example.org")
    ask(lab, "wrong_block")
    lab.agent.heartbeat()
    assert answer(lab, pending(lab)[0], approved).status_code == 200
    lab.agent.heartbeat()
    assert DomainFilter(lab.agent.filter_policy()).decide("www.example.org").blocked is not approved


def test_unblock_app_with_hash_rule():
    from agent.filters.app_control import AppMatcher
    from agent.filters.policy import FilterPolicy
    rule = {"name": "notepad.exe", "sha256": "a" * 64, "label": "Notepad"}
    policy = {"blocked_apps": [rule, "game.exe"], "allowed_apps": [], "blocked_domains": [], "allowed_domains": [],
              "block_doh": False}
    assert AppMatcher(FilterPolicy.from_dict(policy)).match("notepad.exe", None, "a" * 64)
    new = unblock(policy, "notepad.exe")
    assert new["blocked_apps"] == ["game.exe"] and new["allowed_apps"] == ["notepad.exe"]
    assert AppMatcher(FilterPolicy.from_dict(new)).match("notepad.exe", None, "a" * 64) is None
    assert policy["blocked_apps"][0] is rule               # không sửa chính sách cũ (cần cho nhật ký)


def test_other_parent_cannot_answer(lab):
    from fastapi.testclient import TestClient
    from server.security import password_hash
    ask(lab)
    lab.agent.heartbeat()
    with lab.app.state.db.transaction() as conn:
        run(conn, "INSERT INTO parents(id,username,password) VALUES('q','khac',?)", (password_hash("matkhau-nguoi-khac"),))
    with TestClient(lab.app, base_url="https://testserver") as other:
        csrf = other.post("/auth/login", json={"username": "khac", "password": "matkhau-nguoi-khac"}).json()["csrf"]
        r = other.post(f"/parent/requests/{pending(lab)[0]['id']}/respond", json={"approved": True},
                       headers={"X-CSRF-Token": csrf})
    assert r.status_code == 404 and len(pending(lab)) == 1
