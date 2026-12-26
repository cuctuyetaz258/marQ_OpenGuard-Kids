"""Đặt tên đăng nhập của phụ huynh khi cài server."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import seed
from server.models import Database, rows


def usernames(path):
    db = Database(path)
    with db.transaction() as conn:
        found = [r["username"] for r in rows(conn, "SELECT username FROM parents")]
    db.engine.dispose()
    return found


@pytest.mark.parametrize("name", ["parent", "me_lan", "ba.minh-2", "abc"])
def test_plain_names_are_accepted(name):
    assert seed.username_error(name) == ""


@pytest.mark.parametrize("name", ["mẹ_lan", "me lan", "ab", "a" * 33, "_lan", "me/lan", "admin", "device", ""])
def test_accents_spaces_and_reserved_names_are_rejected(name):
    assert seed.username_error(name)


@pytest.mark.parametrize("typed, saved", [(["Mẹ Lan", "Me_Lan"], "me_lan"), ([""], "parent")])
def test_installer_asks_again_until_name_and_password_are_valid(tmp_path, monkeypatch, typed, saved):
    path = tmp_path / "a.sqlite"
    names, passwords = iter(typed), iter(["ngan", "mat-khau-thu-nghiem"])
    monkeypatch.setenv("OGK_DB_PATH", str(path))
    monkeypatch.setattr(sys, "argv", ["seed"])
    monkeypatch.setattr("builtins.input", lambda _: next(names))
    monkeypatch.setattr(seed.getpass, "getpass", lambda _: next(passwords))
    seed.main()
    assert usernames(path) == [saved]
