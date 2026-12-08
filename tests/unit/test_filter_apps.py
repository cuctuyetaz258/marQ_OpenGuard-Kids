"""Unit test TV2 — kiểm soát ứng dụng theo tên tiến trình và SHA-256."""

import hashlib
import os

from agent.filters.app_control import AppMatcher, WINDOWS_DIR, explain, sha256_file
from agent.filters.policy import FilterPolicy


def make_exe(tmp_path, name, content=b"MZ fake program body"):
    path = tmp_path / name
    path.write_bytes(content)
    return str(path)


def test_sha256_matches_hashlib(tmp_path):
    exe = make_exe(tmp_path, "a.exe", b"x" * 3_000_000)
    assert sha256_file(exe) == hashlib.sha256(b"x" * 3_000_000).hexdigest()


def test_renamed_app_is_still_detected_by_hash(tmp_path):
    original = make_exe(tmp_path, "notepad.exe")
    digest = sha256_file(original)
    policy = FilterPolicy.from_dict({"set_by": "Mẹ", "blocked_apps": [
        {"name": "notepad.exe", "sha256": digest, "label": "Notepad"}]})
    renamed = make_exe(tmp_path, "game.exe")   # cùng nội dung, khác tên
    m = AppMatcher(policy).match("game.exe", renamed, sha256_file(renamed))
    assert m is not None and m.how == "sha256" and m.renamed
    assert "đổi tên" in explain(m)


def test_block_by_name_and_unrelated_app_allowed(tmp_path):
    policy = FilterPolicy.from_dict({"blocked_apps": ["robloxplayerbeta.exe"]})
    matcher = AppMatcher(policy)
    assert matcher.match("RobloxPlayerBeta.exe", None, "00" * 32).how == "name"
    assert matcher.match("winword.exe", None, "11" * 32) is None


def test_allowed_hash_overrides_block_by_name():
    policy = FilterPolicy.from_dict({"blocked_apps": ["game.exe"],
                                     "allowed_apps": [{"sha256": "ab" * 32}]})
    assert AppMatcher(policy).match("game.exe", None, "ab" * 32) is None


def test_system_process_protected_only_inside_windows_folder(tmp_path):
    fake = make_exe(tmp_path, "explorer.exe", b"game disguised as explorer")
    policy = FilterPolicy.from_dict({"blocked_apps": [
        {"name": "explorer.exe"}, {"sha256": sha256_file(fake), "label": "Game"}]})
    matcher = AppMatcher(policy)
    real = os.path.join(WINDOWS_DIR, "explorer.exe")
    assert matcher.match("explorer.exe", real, "cd" * 32) is None   # explorer thật: không đụng
    assert matcher.match("explorer.exe", fake, sha256_file(fake)) is not None  # giả danh: chặn
