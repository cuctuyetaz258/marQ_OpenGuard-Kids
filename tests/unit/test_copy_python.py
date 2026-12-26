"""Bộ cài dùng bản Python riêng trong Program Files, không phụ thuộc bản gốc mà trẻ có thể sửa."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "agent" / "scripts"


@pytest.mark.skipif(sys.platform != "win32", reason="Chỉ chạy trên Windows")
def test_copied_python_does_not_use_the_original(tmp_path):
    source, home, venv = Path(sys.base_prefix), tmp_path / "app" / "python", tmp_path / "venv"
    copy = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPTS / "copy_python.ps1"),
         "-Source", str(source), "-Target", str(home)], capture_output=True)
    assert copy.returncode == 0, copy.stdout
    assert not any((home / "Lib" / "site-packages").iterdir())      # không mang theo gói lạ của bản gốc
    subprocess.run([home / "python.exe", "-m", "venv", "--without-pip", venv], check=True)
    code = "import sys, os, ssl, sqlite3, tkinter, json; print(json.dumps([sys.base_prefix, os.__file__, ssl.__file__, *sys.path]))"
    out = subprocess.run([venv / "Scripts" / "python.exe", "-I", "-X", "utf8", "-c", code], check=True, capture_output=True)
    used = [Path(p) for p in json.loads(out.stdout) if p]
    assert used and all(p.is_relative_to(tmp_path) for p in used)


def test_installer_builds_the_venv_from_the_copy():
    text = (SCRIPTS / "install.ps1").read_text(encoding="utf-8-sig")
    assert "copy_python.ps1" in text
    assert "\npython -m venv" not in text
    assert text.index("copy_python.ps1") < text.index("-m venv $venv") < text.index("service.py\") install")
