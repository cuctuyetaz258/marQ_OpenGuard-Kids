r"""Chạy riêng phiên nghiệm thu TV1 khi cổng 8443 đã có server demo.

Từ thư mục dự án: .\.venv\Scripts\python.exe -B tests/network/start_windows_lab.py
Để khởi động lại, dùng cùng lệnh. Chỉ lắng nghe trên loopback.
"""
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.main import create_app
from server.models import Database, one


def main():
    tls = ROOT / ".lab-tls"
    cert, key = tls / "server.pem", tls / "server.key"
    master, db = tls / "tv1_master.key", ROOT / "tv1_lab.sqlite"
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cert, key)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8444))
    if not master.exists():
        if db.exists():
            raise SystemExit("Thiếu khóa của dữ liệu TV1. Hãy khôi phục khóa gốc.")
        with master.open("x", encoding="ascii") as f:
            f.write(secrets.token_hex(32))

    store = Database(db)
    try:
        with store.transaction() as conn:
            empty = one(conn, "SELECT count(*) n FROM parents")["n"] == 0
    finally:
        store.engine.dispose()
    print("OpenGuard Kids | TV1 | https://localhost:8444", flush=True)
    if empty:
        print("Tạo tài khoản web phụ huynh thử. Không dùng mật khẩu Windows.", flush=True)
        subprocess.run([sys.executable, "-B", "-m", "server.seed"], cwd=ROOT,
                       env={**os.environ, "OGK_DB_PATH": str(db)}, check=True)
    app = create_app(db_path=db, master_key=master.read_text(encoding="ascii").strip(), host="localhost")
    uvicorn.run(app, host="127.0.0.1", port=8444, ssl_certfile=str(cert), ssl_keyfile=str(key), access_log=False)


if __name__ == "__main__":
    main()
