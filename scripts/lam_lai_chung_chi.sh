#!/bin/bash
# Làm lại chứng chỉ server khi máy Mac đổi mạng (đổi IP).
# Giữ nguyên CA (certs/ca.crt, certs/ca.key) nên agent không cần ca.crt mới.
#
# Cách dùng (đứng ở thư mục beduyai):
#   bash scripts/lam_lai_chung_chi.sh            # tự lấy IP Wi-Fi (en0)
#   bash scripts/lam_lai_chung_chi.sh 192.168.1.25   # tự nhập IP
set -euo pipefail

CERTS="certs"
IP="${1:-$(ipconfig getifaddr en0 2>/dev/null || true)}"

if [ -z "$IP" ]; then
  echo "[LỖI] Không lấy được IP. Máy đã nối mạng chưa? Hoặc tự nhập: bash $0 <IP>"
  exit 1
fi
for f in ca.crt ca.key server.key server.csr; do
  if [ ! -f "$CERTS/$f" ]; then
    echo "[LỖI] Thiếu $CERTS/$f. Phải tạo CA và khóa server trước (bước 37.5)."
    exit 1
  fi
done

echo "IP mới của Mac: $IP"

printf "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:%s\nbasicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n" "$IP" > "$CERTS/server.ext"

openssl x509 -req -in "$CERTS/server.csr" -CA "$CERTS/ca.crt" -CAkey "$CERTS/ca.key" \
  -CAcreateserial -out "$CERTS/server.crt" -days 365 -extfile "$CERTS/server.ext" 2>/dev/null

echo
openssl x509 -in "$CERTS/server.crt" -noout -text | grep -A1 -E "Subject Alternative Name|Authority Key Identifier"
echo
openssl verify -CAfile "$CERTS/ca.crt" "$CERTS/server.crt"
echo
echo "SHA-256 của ca.crt (phải giống lúc đã đối chiếu với Trí):"
shasum -a 256 "$CERTS/ca.crt"
echo
echo "Xong. Chạy server:"
echo "  BEDUYAI_COOKIE_SECURE=1 uvicorn main:app --app-dir server --host 0.0.0.0 --port 8443 --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt"
echo "Nhắn Trí đặt server_url = https://$IP:8443"
