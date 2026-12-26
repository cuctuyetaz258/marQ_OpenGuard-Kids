"""Run once as administrator after creating the protected directories."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket

from sync import Remote, RemoteError
from device_identity import save_identity


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("server")
    parser.add_argument("--lab-username", help="Explicit Windows test-account name, e.g. COMPUTER\\Child")
    parser.add_argument("--enable-filters",action="store_true")
    parser.add_argument("--dns-port",type=int,default=15353,
                        help="UDP 5353 is taken by Windows mDNS (WinError 10013); use 53 only on a lab VM")
    parser.add_argument("--enable-app-enforcement",action="store_true")
    args=parser.parse_args()
    if args.enable_app_enforcement and (not args.lab_username or not args.enable_filters):
        parser.error("App enforcement requires --enable-filters and a designated lab username")
    root=Path(os.environ["ProgramData"])/"OpenGuardKids"
    folder=root/"private"
    if (folder/"device.json").exists() or (folder/"device.dpapi").exists():
        parser.error("Device already enrolled")
    remote=Remote(args.server,folder/"server.pem")
    code=getpass.getpass("Pairing code (8 characters): ").strip()
    if len(code)!=8:
        parser.error("Expected 8 characters")
    fingerprint=hashlib.sha256((socket.gethostname()+secrets.token_hex(16)).encode()).hexdigest()
    try:
        identity=remote.call("/enroll",{"code":code,"fingerprint":fingerprint})
    except RemoteError as exc:
        parser.error("Mã ghép sai hoặc đã hết hạn. Hãy tạo mã mới trên trang phụ huynh." if exc.status==401 else str(exc))
    except OSError as exc:
        parser.error(f"Không kết nối được tới {args.server}: {exc}")
    config={key:identity[key] for key in ("device_id","child_id","refresh_token","hmac_key")}
    config.update(server=args.server,ipc_key=secrets.token_hex(32),lab_username=args.lab_username,
                  enable_filters=args.enable_filters,dns_port=args.dns_port,enable_app_enforcement=args.enable_app_enforcement)
    (root/"desktop.key").write_text(config["ipc_key"])
    save_identity(folder/"device.dpapi",config)


if __name__=="__main__":
    main()
