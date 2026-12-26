"""Tạo tài khoản quản trị máy chủ. Chỉ tạo được từ dòng lệnh trên máy chủ, không có đường API nào.

    python server/tao_admin.py quantri@beduyai.local

Admin chỉ xem số tổng (GET /admin/overview), không xem được dữ liệu của gia đình nào.
"""
import getpass
import sqlite3
import sys

from main import audit, db, ph


def create_admin(email, password):
    if len(password) < 10:
        raise ValueError("Mật khẩu phải có ít nhất 10 ký tự")
    with db() as conn:
        cur = conn.execute("INSERT INTO users (email, password_hash, role) VALUES (?, ?, 'admin')",
                           (email, ph.hash(password)))
        audit(conn, cur.lastrowid, "admin_created", email)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        create_admin(sys.argv[1], getpass.getpass("Mật khẩu (≥ 10 ký tự, không hiện khi gõ): "))
    except (ValueError, sqlite3.IntegrityError) as e:
        sys.exit(f"Không tạo được: {e}")
    print("Đã tạo tài khoản quản trị", sys.argv[1])
