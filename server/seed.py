"""Create a parent account for a local, synthetic lab."""
import argparse
import getpass
import sys
import uuid

from .models import Database, default_db_path, one, run
from .security import password_hash


def main():
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    args = parser.parse_args()
    username = args.username.strip().lower()
    path = default_db_path()
    db = Database(path)
    with db.transaction() as conn:
        if one(conn, "SELECT id FROM parents WHERE username=?", (username,)):
            parser.error(f"Tài khoản '{username}' đã có trong {path}")
    pw = getpass.getpass("Mật khẩu (từ 10 ký tự, không hiện khi gõ): ")
    try:
        hashed = password_hash(pw)
    except ValueError:
        parser.error("Mật khẩu phải dài từ 10 đến 256 ký tự")
    with db.transaction() as conn:
        run(conn, "INSERT INTO parents(id,username,password) VALUES(?,?,?)", (str(uuid.uuid4()), username, hashed))
    print(f"Đã tạo tài khoản phụ huynh trong {path}")


if __name__ == "__main__":
    main()
