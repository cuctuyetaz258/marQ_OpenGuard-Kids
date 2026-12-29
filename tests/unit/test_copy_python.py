"""Bộ cài dùng bản Python riêng trong Program Files, không phụ thuộc bản gốc mà trẻ có thể sửa."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "agent" / "scripts"


@pytest.fixture
def private_python(tmp_path):
    if sys.platform != "win32":
        pytest.skip("Chỉ chạy trên Windows")
    app = tmp_path / "OpenGuard Kids"
    source, home, venv = Path(sys.base_prefix), app / "python", app / ".venv"
    copy = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPTS / "copy_python.ps1"),
         "-Source", str(source), "-Target", str(home)], capture_output=True)
    assert copy.returncode == 0, copy.stdout
    assert not any((home / "Lib" / "site-packages").iterdir())      # không mang theo gói lạ của bản gốc
    subprocess.run([home / "python.exe", "-m", "venv", "--without-pip", venv], check=True)
    return home, venv


def test_copied_python_does_not_use_the_original(tmp_path, private_python):
    home, venv = private_python
    code = "import sys, os, ssl, sqlite3, tkinter, json; print(json.dumps([sys.base_prefix, os.__file__, ssl.__file__, *sys.path]))"
    out = subprocess.run([venv / "Scripts" / "python.exe", "-I", "-X", "utf8", "-c", code], check=True, capture_output=True)
    used = [Path(p) for p in json.loads(out.stdout) if p]
    assert used and all(p.is_relative_to(tmp_path) for p in used)


def test_service_host_loads_servicemanager(tmp_path, private_python):
    """Chạy trợ giúp của host thật trên tệp tạm, không đăng ký service hay cần quyền admin."""
    home, venv = private_python
    service_manager = pytest.importorskip("servicemanager")
    win32 = Path(service_manager.__file__).parent
    host = win32 / "pythonservice.exe"
    if not host.exists():
        host = Path(sys.exec_prefix) / host.name
    shutil.copy2(host, venv)
    for src in (home, win32.parent / "pywin32_system32"):
        for dll in src.glob("*.dll"):
            shutil.copy2(dll, venv)
    target = venv / "Lib" / "site-packages" / "win32"
    target.mkdir(exist_ok=True)
    shutil.copy2(service_manager.__file__, target)
    shutil.copy2(SCRIPTS / "pythonservice._pth", venv)
    result = subprocess.run([venv / host.name, "-help"], cwd=tmp_path, capture_output=True, timeout=15)
    assert b"-debug" in result.stdout.replace(b"\0", b""), result.stderr


def test_installer_builds_the_venv_from_the_copy():
    text = (SCRIPTS / "install.ps1").read_text(encoding="utf-8-sig")
    assert "copy_python.ps1" in text
    assert "\npython -m venv" not in text
    assert text.index("copy_python.ps1") < text.index("-m venv $venv") < text.index("service.py\") install")
    assert text.index("pythonservice._pth") < text.index("Start-Service OpenGuardKids")
