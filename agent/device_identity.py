"""Protect the enrolled identity on Windows with machine-scope DPAPI and private ACL."""
import json
from pathlib import Path

def save_identity(path,config):
    import win32crypt
    raw=json.dumps(config,ensure_ascii=False).encode()
    encrypted=win32crypt.CryptProtectData(raw,"OpenGuard Kids",None,None,None,4)
    with Path(path).open("xb") as f: f.write(encrypted)

def load_identity(path):
    import win32crypt
    _,raw=win32crypt.CryptUnprotectData(Path(path).read_bytes(),None,None,None,0)
    return json.loads(raw)
