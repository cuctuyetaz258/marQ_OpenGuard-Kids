"""Hỏi mật khẩu phụ huynh trước khi gỡ. scripts/uninstall.ps1 gọi tệp này, chỉ gỡ khi mã thoát là 0.

Mật khẩu được gửi tới server qua TLS đã ghim chứng chỉ để kiểm tra, không lưu lại trên máy của trẻ.
"""
import getpass
import os
import sys
from pathlib import Path

from sync import RemoteError

MESSAGES = {
    401: "Sai tài khoản hoặc mật khẩu, hoặc tài khoản này không quản lý trẻ đang dùng máy.",
    429: "Đã nhập sai quá nhiều lần. Hãy thử lại sau 15 phút.",
    404: "Server không nhận ra máy này. Hãy gỡ tay theo agent/README.md.",
}


def confirm(remote, config, username, password):
    """Trả về (được phép gỡ, câu thông báo)."""
    try:
        remote.call("/device/uninstall", {
            "device_id": config["device_id"], "refresh_token": config["refresh_token"],
            "username": username, "password": password,
        })
    except RemoteError as exc:
        if exc.status == 410:
            return True, "Phụ huynh đã thu hồi máy này trên trang phụ huynh."
        return False, MESSAGES.get(exc.status, f"Server từ chối (mã {exc.status}).")
    except (OSError, ValueError) as exc:
        return False, f"Không kết nối được tới server nên chưa thể kiểm tra mật khẩu: {exc}"
    return True, "Mật khẩu đúng. Server đã ghi nhận việc gỡ ứng dụng."


def main():
    from device_identity import load_identity
    from sync import Remote

    sys.stdout.reconfigure(errors="replace")   # không để lỗi bảng mã làm hỏng mã thoát
    folder = Path(os.environ["ProgramData"]) / "OpenGuardKids" / "private"
    config = load_identity(folder / "device.dpapi")
    username = input("Tài khoản phụ huynh: ").strip()
    password = getpass.getpass("Mật khẩu phụ huynh: ")
    allowed, message = confirm(Remote(config["server"], folder / "server.pem"), config, username, password)
    print(message)
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.exit(main())
