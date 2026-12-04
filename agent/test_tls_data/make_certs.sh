#!/usr/bin/env bash
# Tạo chứng chỉ thử cho test_tls.py. Chạy trong Git Bash: bash agent/test_tls_data/make_certs.sh
#
# Liên quan OSI: TLS ở tầng 6. Lúc bắt tay, server đưa chứng chỉ; agent kiểm CA nào ký,
# địa chỉ trong chứng chỉ (SAN) có khớp IP trong server_url không, và còn hạn không.
# Mỗi file .pem dưới đây là 1 "server" (chứng chỉ + khóa) sai/đúng theo 1 kiểu:
#   good.pem        CA thử ký, SAN = IP:127.0.0.1        -> agent phải CHẤP NHẬN (đối chứng)
#   rogue.pem       CA lạ ký (kẻ giả làm server)         -> phải TỪ CHỐI
#   wrong_host.pem  CA thử ký nhưng cho IP 192.0.2.10    -> phải TỪ CHỐI
#   expired.pem     CA thử ký, hết hạn từ năm 2021        -> phải TỪ CHỐI
# ca_test.crt đóng vai ca.crt của nhóm. Mọi khóa ở đây CHỈ để test; khóa của 2 CA bị xóa sau khi ký.
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1  # Git Bash: không biến "/CN=..." thành đường dẫn Windows

new_ca() {  # $1 = tên file, $2 = tên CA
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
    -keyout "$1.key" -out "$1.crt" -subj "/CN=$2" \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
}

new_server() {  # $1 = tên file, $2 = CA ký, $3 = SAN, còn lại = hạn dùng
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
    -CA "$2.crt" -CAkey "$2.key" -keyout "$1.key" -out "$1.crt" -subj "/CN=$1" \
    -addext "basicConstraints=CA:FALSE" -addext "subjectAltName=$3" "${@:4}"
  cat "$1.crt" "$1.key" > "$1.pem"
  rm "$1.crt" "$1.key"
}

new_ca ca_test "BeDuyAI Test CA"
new_ca rogue_ca "Ke Gia Mao CA"
new_server good       ca_test  IP:127.0.0.1  -days 3650
new_server rogue      rogue_ca IP:127.0.0.1  -days 3650
new_server wrong_host ca_test  IP:192.0.2.10 -days 3650
new_server expired    ca_test  IP:127.0.0.1  -not_before 20200101000000Z -not_after 20210101000000Z
rm ca_test.key rogue_ca.key rogue_ca.crt
