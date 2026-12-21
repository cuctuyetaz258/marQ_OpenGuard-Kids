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


# ---------------------------------------------------------------- đóng tiến trình thất bại
class _FakePsutil:
    """psutil giả: một tiến trình khớp luật nhưng không đóng được (AccessDenied)."""

    class NoSuchProcess(Exception): ...
    class AccessDenied(Exception): ...
    class TimeoutExpired(Exception): ...

    def __init__(self, exe_path, deny):
        self.exe_path, self.deny = exe_path, deny

    def process_iter(self, attrs):
        fake = self

        class Proc:
            info = {"pid": 4242, "name": "game.exe", "exe": fake.exe_path, "create_time": 1.0}

            def terminate(self):
                if fake.deny:
                    raise fake.AccessDenied()

            def wait(self, timeout=None):
                return 0

            def kill(self):
                if fake.deny:
                    raise fake.AccessDenied()

        return [Proc()]


def _controller_with_fake(monkeypatch, tmp_path, deny):
    from agent.filters import app_control
    exe = make_exe(tmp_path, "game.exe")
    fake = _FakePsutil(exe, deny)
    monkeypatch.setattr(app_control, "psutil", fake)
    policy = FilterPolicy.from_dict({"set_by": "Mẹ", "blocked_apps": [
        {"name": "game.exe", "sha256": sha256_file(exe), "label": "Trò chơi"}]})
    notices, events = [], []
    ctl = app_control.AppController(policy, notice_sink=notices.append,
                                    event_sink=events.append)
    return ctl, notices, events


def test_access_denied_is_not_reported_as_closed(monkeypatch, tmp_path):
    ctl, notices, events = _controller_with_fake(monkeypatch, tmp_path, deny=True)
    assert ctl.scan_once() == []          # không tính là đã chặn
    assert notices == [] and events == [] # không báo sai "đã được đóng lại"
    assert len(ctl.failed) == 1           # nhưng có ghi nhận là đóng thất bại


def test_successful_close_is_reported(monkeypatch, tmp_path):
    ctl, notices, events = _controller_with_fake(monkeypatch, tmp_path, deny=False)
    assert len(ctl.scan_once()) == 1
    assert len(notices) == 1 and events[0]["type"] == "blocked_app"
    assert ctl.failed == []


# ---------------------------------------------------------------- ứng dụng VPN (luật hệ thống)
def test_vpn_apps_blocked_by_default_including_background_service():
    m = AppMatcher(FilterPolicy())
    for name in ["Cloudflare WARP.exe", "warp-svc.exe", "ProtonVPN.exe", "psiphon3.exe"]:
        hit = m.match(name, None, None)
        assert hit is not None and hit.system, name
    assert m.match("chrome.exe", None, None) is None


def test_parent_can_allow_vpn_app_and_parent_rule_keeps_owner():
    p = FilterPolicy.from_dict({"allowed_apps": ["protonvpn.exe"],
                                "blocked_apps": [{"name": "nordvpn.exe", "label": "Bố mẹ chặn"}]})
    m = AppMatcher(p)
    assert m.match("protonvpn.exe", None, None) is None          # phụ huynh cho phép
    hit = m.match("nordvpn.exe", None, None)
    assert hit is not None and not hit.system and hit.rule.label == "Bố mẹ chặn"
    assert AppMatcher(FilterPolicy.from_dict({"block_doh": False})).match(
        "warp-svc.exe", None, None) is None                      # tắt chống đi vòng


# ---------------------------------------------------------------- tên gốc trong tệp (OriginalFilename)
def test_original_filename_is_read_from_exe(tmp_path):
    from fake_pe import make_pe
    from agent.filters.pe_info import original_filename, version_strings
    exe = tmp_path / "abc.exe"
    make_pe(exe, {"CompanyName": "Proton AG", "OriginalFilename": "ProtonVPN.exe",
                  "ProductName": "ProtonVPN"})
    assert original_filename(str(exe)) == "protonvpn.exe"      # đổi tên tệp không đổi được giá trị này
    assert version_strings(str(exe))["CompanyName"] == "Proton AG"


def test_original_filename_missing_or_broken_file_is_safe(tmp_path):
    from agent.filters.pe_info import original_filename
    plain = tmp_path / "a.exe"
    plain.write_bytes(b"MZ" + b"\0" * 200)                     # không phải PE hợp lệ
    assert original_filename(str(plain)) is None
    assert original_filename(str(tmp_path / "khong_co.exe")) is None


def test_renamed_vpn_caught_by_original_name_even_with_new_hash():
    m = AppMatcher(FilterPolicy())                              # chỉ có luật hệ thống (danh sách VPN)
    hit = m.match("abc.exe", r"C:\Users\em\abc.exe", "ff" * 32, "protonvpn.exe")
    assert hit is not None and hit.how == "original_name" and hit.renamed and hit.system
    assert "đổi tên" in explain(hit)
    # Tệp khác có tên gốc không thuộc danh sách: không chặn
    assert m.match("abc.exe", r"C:\Users\em\abc.exe", "ff" * 32, "charmap.exe") is None


def test_parent_allow_still_wins_over_original_name():
    p = FilterPolicy.from_dict({"allowed_apps": ["protonvpn.exe"]})
    assert AppMatcher(p).match("abc.exe", None, None, "protonvpn.exe") is None


def test_real_windows_exe_original_filename():
    import os, sys
    import pytest
    from agent.filters.pe_info import original_filename
    path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "charmap.exe")
    if sys.platform != "win32" or not os.path.exists(path):
        pytest.skip("chỉ chạy trên Windows")
    assert original_filename(path) == "charmap.exe"


# ---------------------------------------------------------------- chữ ký số Authenticode (vpn_signers.csv)
from agent.filters.authenticode import SignerInfo  # noqa: E402

CF_OK = SignerInfo(valid=True, publisher="Cloudflare, Inc.")
CF_BAD = SignerInfo(valid=False, publisher="Cloudflare, Inc.")
WARP_DIR = r"C:\Program Files\Cloudflare\Cloudflare WARP"


def test_signer_csv_is_loaded():
    from agent.filters.categories import default_db
    db = default_db()
    assert db.signer_match("cloudflare, inc.", "Cloudflare One Client") is not None
    assert db.signer_match("Cloudflare, Inc.", "warp-svc") is not None
    assert db.signer_match("Cloudflare, Inc.", "cloudflared") is None     # phần mềm khác cùng hãng
    assert db.signer_match("Cloudflare Inc", "Cloudflare One Client") is None  # khớp CHÍNH XÁC


def test_renamed_vpn_without_original_name_caught_by_signature():
    m = AppMatcher(FilterPolicy())
    # bản sao warp-svc.exe đổi tên: không có OriginalFilename, SHA-256 bất kỳ
    hit = m.match("hoc_toan.exe", r"C:\Users\em\hoc_toan.exe", "ee" * 32, None, CF_OK, "warp-svc")
    assert hit is not None and hit.how == "signature" and hit.system and hit.renamed
    assert "chữ ký số" in explain(hit) and "đổi tên" in explain(hit)


def test_invalid_signature_is_not_blocked():
    m = AppMatcher(FilterPolicy())
    assert m.match("hoc_toan.exe", r"C:\x\hoc_toan.exe", "ee" * 32, None, CF_BAD, "warp-svc") is None


def test_publisher_matches_but_product_does_not():
    m = AppMatcher(FilterPolicy())
    assert m.match("tunnel.exe", r"C:\x\tunnel.exe", "ee" * 32, None, CF_OK, "cloudflared") is None
    other = SignerInfo(valid=True, publisher="Python Software Foundation")
    assert m.match("py2.exe", r"C:\x\py2.exe", "ee" * 32, None, other, "Python") is None


def test_parent_allow_wins_over_signature():
    p = FilterPolicy.from_dict({"allowed_apps": ["hoc_toan.exe"]})
    assert AppMatcher(p).match("hoc_toan.exe", r"C:\x\hoc_toan.exe", "ee" * 32, None,
                               CF_OK, "Cloudflare One Client") is None


def test_signature_rule_off_when_block_doh_disabled():
    p = FilterPolicy.from_dict({"block_doh": False})
    assert AppMatcher(p).match("hoc_toan.exe", r"C:\x\hoc_toan.exe", "ee" * 32, None,
                               CF_OK, "Cloudflare One Client") is None


def test_signer_info_non_windows_returns_none(monkeypatch):
    from agent.filters import authenticode
    monkeypatch.setattr(authenticode, "_api", None)
    monkeypatch.setattr(authenticode, "_api_failed", False)
    monkeypatch.setattr(authenticode.sys, "platform", "linux")
    assert authenticode.signer_info(__file__) is None


def _ps_signer(path):
    """CN người ký theo Get-AuthenticodeSignature (bỏ dấu ngoặc kép của PowerShell)."""
    import subprocess
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"(Get-AuthenticodeSignature -LiteralPath '{path}').SignerCertificate.GetNameInfo('SimpleName', $false)"],
        capture_output=True, text=True, timeout=60)
    if result.returncode != 0 or not result.stdout.strip():
        import pytest
        pytest.skip("PowerShell Authenticode comparator unavailable: " + result.stderr.strip()[:180])
    return result.stdout.strip()


def test_signer_info_python_exe_matches_powershell():
    import sys
    import pytest
    if sys.platform != "win32":
        pytest.skip("chỉ chạy trên Windows")
    from agent.filters.authenticode import signer_info
    info = signer_info(sys.executable)
    if info is None:
        pytest.skip(f"{sys.executable} không có chữ ký nhúng (không phải bản python.org)")
    assert info.valid
    assert info.publisher == _ps_signer(sys.executable)
    assert info.publisher == "Python Software Foundation"


def test_signer_info_unsigned_file(tmp_path):
    import sys
    import pytest
    if sys.platform != "win32":
        pytest.skip("chỉ chạy trên Windows")
    from fake_pe import make_pe
    from agent.filters.authenticode import signer_info
    exe = tmp_path / "unsigned.exe"
    make_pe(exe, {"ProductName": "Cloudflare One Client"})
    info = signer_info(str(exe))
    assert info is None or not info.valid
    assert signer_info(str(tmp_path / "khong_co.exe")) is None


def test_signer_info_real_warp():
    import os, sys
    import pytest
    path = os.path.join(WARP_DIR, "Cloudflare WARP.exe")
    if sys.platform != "win32" or not os.path.exists(path):
        pytest.skip("cần Windows có cài Cloudflare WARP")
    from agent.filters.authenticode import signer_info
    from agent.filters.pe_info import version_strings
    info = signer_info(path)
    assert info is not None and info.valid and info.publisher == _ps_signer(path)
    hit = AppMatcher(FilterPolicy()).match("hoc_toan.exe", r"C:\x\hoc_toan.exe", None, None,
                                           info, version_strings(path).get("ProductName"))
    assert hit is not None and hit.how == "signature"
