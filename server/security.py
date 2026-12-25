import hashlib
import hmac
import json
import secrets
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def token():
    return secrets.token_urlsafe(32)

def password_hash(password):
    if not 10 <= len(password) <= 256:
        raise ValueError("Password must contain 10-256 characters")
    salt = os.urandom(16)
    result = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64*1024*1024)
    return salt.hex()+":"+result.hex()

def password_match(password, stored):
    try:
        if len(password) > 256: return False
        salt, expected = stored.split(":")
        result = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64*1024*1024)
        return hmac.compare_digest(result.hex(), expected)
    except (ValueError, TypeError):
        return False

def sign(value, key):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hmac.digest(bytes.fromhex(key), raw, "sha256").hex()

class Vault:
    def __init__(self, key):
        self.aes = AESGCM(bytes.fromhex(key))
    def encrypt(self, value, context):
        nonce = os.urandom(12)
        return (nonce+self.aes.encrypt(nonce,value.encode(),context.encode())).hex()
    def decrypt(self, value, context):
        raw = bytes.fromhex(value)
        return self.aes.decrypt(raw[:12], raw[12:],context.encode()).decode()
