"""Unit test TV3 — bảo mật mật khẩu, mã hóa khóa và chữ ký HMAC."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.security import password_hash, password_match, sign


def test_password_hash_and_match():
    h = password_hash("matkhau-an-toan-123")
    assert h != "matkhau-an-toan-123"
    assert password_match("matkhau-an-toan-123", h) is True
    assert password_match("sai-mat-khau", h) is False


def test_password_hash_uses_random_salt():
    h1 = password_hash("cung-mot-mat-khau")
    h2 = password_hash("cung-mot-mat-khau")
    assert h1 != h2


def test_hmac_sign_deterministic():
    key = "ab" * 32
    payload = {"id": "p1", "weekday_minutes": 60, "reason": "Giờ học"}
    assert sign(payload, key) == sign(dict(reason="Giờ học", id="p1", weekday_minutes=60), key)


def test_hmac_sign_detects_tampering():
    key = "ab" * 32
    payload = {"id": "p1", "weekday_minutes": 60}
    tampered = {"id": "p1", "weekday_minutes": 120}
    assert sign(payload, key) != sign(tampered, key)


def test_hmac_sign_depends_on_device_key():
    payload = {"id": "p1", "type": "add_time"}
    assert sign(payload, "aa" * 32) != sign(payload, "bb" * 32)