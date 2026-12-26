"""Gỡ cài đặt hợp pháp: cần mật khẩu phụ huynh, có ghi sự kiện gỡ (F4)."""
import json

import pytest

from server.models import one, run
from server.security import password_hash
from test_acceptance_sync import lab  # noqa: F401  (fixture dùng chung)
from uninstall import confirm

PASSWORD = "matkhau-thu-nghiem"


def uninstall(lab, username="me", password=PASSWORD):
    return confirm(lab.agent.remote, lab.agent.config, username, password)[0]


def device(lab):
    return lab.web.get("/parent/children").json()[0]["devices"][0]


def test_right_password_revokes_and_is_logged(lab):
    assert uninstall(lab)
    assert device(lab)["revoked"]
    entry = lab.web.get(f"/parent/children/{lab.child}/audit").json()[0]
    assert entry["action"] == "uninstall" and entry["actor"] == "me"
    assert entry["new"] == {"device_id": lab.agent.config["device_id"]}
    assert PASSWORD not in json.dumps(entry)
    assert uninstall(lab, password="gi-cung-duoc")   # chạy lại sau khi gỡ dở: máy đã bị thu hồi


def test_wrong_password_changes_nothing_then_locks(lab):
    for _ in range(5):
        assert not uninstall(lab, password="sai-mat-khau")
    assert not uninstall(lab)                        # đúng mật khẩu nhưng đang bị khóa 15 phút
    assert not device(lab)["revoked"]
    lab.agent.heartbeat()                            # máy vẫn được quản lý bình thường


@pytest.mark.parametrize("role", ["parent", "child-view"])
def test_other_account_cannot_uninstall(lab, role):
    with lab.app.state.db.transaction() as conn:
        run(conn, "INSERT INTO parents(id,username,password,role) VALUES('q','khac',?,?)", (password_hash("matkhau-nguoi-khac"), role))
    assert not uninstall(lab, "khac", "matkhau-nguoi-khac")
    assert not device(lab)["revoked"]


def test_child_view_of_same_family_cannot_uninstall(lab):
    with lab.app.state.db.transaction() as conn:
        run(conn, "UPDATE parents SET role='child-view' WHERE id='p'")
    assert not uninstall(lab)


def test_password_alone_is_not_enough(lab):
    config = dict(lab.agent.config, refresh_token="khong-phai-may-nay")
    assert not confirm(lab.agent.remote, config, "me", PASSWORD)[0]
    with lab.app.state.db.transaction() as conn:
        assert not one(conn, "SELECT revoked FROM devices")["revoked"]


def test_server_unreachable_refuses(lab):
    def offline(*args, **kwargs):
        raise ConnectionRefusedError("offline")
    lab.agent.remote.call = offline
    allowed, message = confirm(lab.agent.remote, lab.agent.config, "me", PASSWORD)
    assert not allowed and "Không kết nối được" in message
