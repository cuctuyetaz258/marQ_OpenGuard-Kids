"""Tạo tài khoản phụ huynh. Không ghi tên thì hỏi, bấm Enter là dùng "parent"."""
import argparse
import getpass
import re
import sys
import uuid

from .models import Database, default_db_path, one, run
from .security import password_hash


USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
RESERVED = {"admin", "device"}   # nhật ký dùng hai tên này cho quản trị viên và máy của trẻ


def username_error(name: str) -> str:
    """Chỉ nhận chữ không dấu: cùng một chữ có dấu có thể được lưu theo hai kiểu mã, nên so sánh dễ sai."""
    if name in RESERVED:
        return f"Tên '{name}' dành riêng cho hệ thống, hãy chọn tên khác."
    if not USERNAME.fullmatch(name):
        return "Tên đăng nhập dài 3 đến 32 ký tự, chỉ gồm chữ không dấu, số và các dấu . _ - (ví dụ me_lan)."
    return ""


def ask_username() -> str:
    while True:
        name = input("Tên đăng nhập của phụ huynh (ví dụ me_lan, bấm Enter để dùng 'parent'): ").strip().lower() or "parent"
        error = username_error(name)
        if not error:
            return name
        print(error)


def main():
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("username", nargs="?")
    args = parser.parse_args()
    username = ask_username() if args.username is None else args.username.strip().lower()
    if username_error(username):
        parser.error(username_error(username))
    path = default_db_path()
    db = Database(path)
    with db.transaction() as conn:
        if one(conn, "SELECT id FROM parents WHERE username=?", (username,)):
            parser.error(f"Tài khoản '{username}' đã có trong {path}")
    while True:
        pw = getpass.getpass("Mật khẩu (từ 10 ký tự, không hiện khi gõ): ")
        try:
            hashed = password_hash(pw)
            break
        except ValueError:
            print("Mật khẩu phải dài từ 10 đến 256 ký tự, hãy gõ lại.")
    with db.transaction() as conn:
        run(conn, "INSERT INTO parents(id,username,password) VALUES(?,?,?)", (str(uuid.uuid4()), username, hashed))
    print(f"Đã tạo tài khoản phụ huynh '{username}' trong {path}")


if __name__ == "__main__":
    main()
