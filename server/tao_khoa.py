"""Tạo khóa bí mật trong file .env (chạy một lần khi cài đặt).

    python server/tao_khoa.py

Chỉ thêm khóa còn thiếu, không bao giờ ghi đè khóa đang có, và không in khóa ra màn hình.
  BEDUYAI_POLICY_KEY : ký chính sách và lệnh (HMAC-SHA256). Agent phải đặt cùng giá trị.
  BEDUYAI_DATA_KEY   : mã hóa trường nhạy cảm trong CSDL (AES-256-GCM). Chỉ máy chủ giữ.
"""
import secrets
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"
KEYS = ("BEDUYAI_POLICY_KEY", "BEDUYAI_DATA_KEY")


def main(env_file=ENV):
    text = env_file.read_text(encoding="utf-8") if env_file.exists() else ""
    have = {line.split("=", 1)[0].strip() for line in text.splitlines()
            if "=" in line and line.split("=", 1)[1].strip()}
    added = [k for k in KEYS if k not in have]
    if added:
        if text and not text.endswith("\n"):
            text += "\n"  # dòng cuối thiếu ký tự xuống dòng thì khóa mới sẽ dính vào nó
        text += "".join(f"{k}={secrets.token_hex(32)}\n" for k in added)
        env_file.write_text(text, encoding="utf-8")
    for k in KEYS:
        print(f"  {k}: {'vừa tạo' if k in added else 'đã có, giữ nguyên'}")
    print(f"File: {env_file} (không đưa lên Git)")
    return added


if __name__ == "__main__":
    main()
