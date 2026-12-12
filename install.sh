#!/usr/bin/env bash
# Install, upgrade, or bring up on a new server. Safe to run again at any time.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$ROOT"
say() { printf '\n==> %s\n' "$*"; }
die() { printf 'LỖI / ERROR: %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "Chạy bằng sudo / Run with sudo: sudo ./install.sh"
[[ "$ROOT" =~ ^[A-Za-z0-9_./-]+$ ]] || die "Đường dẫn không được có khoảng trắng hay ký tự lạ / Unsupported characters in path: $ROOT"
. /etc/os-release
case "$ID" in
  ubuntu|debian) ;;
  *) die "Chỉ hỗ trợ Ubuntu và Debian / Only Ubuntu and Debian are supported (found: $ID)" ;;
esac

if ! command -v curl >/dev/null; then
  apt-get update && apt-get install -y ca-certificates curl
fi

# A wrong clock makes TLS to Docker Hub and Cloudflare fail with confusing errors.
remote_date="$(curl -skI --max-time 10 https://www.cloudflare.com | sed -n 's/^[Dd]ate: //p' | tr -d '\r' || true)"
if [[ -n "$remote_date" ]]; then
  skew=$(( $(date -d "$remote_date" +%s) - $(date +%s) ))
  if (( ${skew#-} > 300 )); then
    die "Đồng hồ máy chủ lệch ${skew}s / Server clock is off by ${skew}s.
  Sửa / Fix: sudo timedatectl set-ntp true
             sudo chronyc makestep                      (chrony)
             sudo systemctl restart systemd-timesyncd   (timesyncd)
  Kiểm tra / Check: timedatectl"
  fi
fi

if ! command -v docker >/dev/null; then
  say "Cài Docker từ kho chính thức / Installing Docker from the official repository"
  apt-get update
  apt-get install -y ca-certificates curl
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$ID $VERSION_CODENAME stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
command -v systemctl >/dev/null && systemctl enable --now docker >/dev/null 2>&1 || true
docker info >/dev/null 2>&1 || die "Docker chưa chạy / Docker is not running"
docker compose version >/dev/null 2>&1 || die "Thiếu Docker Compose v2 / Docker Compose v2 is missing (apt install docker-compose-plugin)"

# Keep earlier choices; the project path is refreshed so a moved folder keeps working.
env_value() { [[ -f .env ]] && sed -n "s/^$1=//p" .env | head -n1 || true; }
PREFIX="${CFP_PREFIX:-$(env_value CFP_PREFIX)}"; PREFIX="${PREFIX:-cfp}"
PORT="${CFP_PORT:-$(env_value CFP_PORT)}"; PORT="${PORT:-8443}"
BIND="${CFP_BIND:-$(env_value CFP_BIND)}"
LAN_IP="$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n1)"
if [[ -z "$BIND" ]]; then
  # Private address: reachable from the local network. Anything else: ask, default to this machine only.
  if [[ "$LAN_IP" =~ ^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]]; then
    BIND=0.0.0.0
  else
    BIND=127.0.0.1
    if [[ -t 0 && -n "$LAN_IP" ]]; then
      printf '\nIP máy chủ / Server IP: %s (ngoài dải nội bộ / not a private range)\n' "$LAN_IP"
      printf '[1] Chỉ mở trên máy chủ, truy cập qua SSH tunnel / Server only, use an SSH tunnel (Enter)\n'
      printf '[2] Mở thẳng https://%s:%s - chỉ trong mạng tin cậy / Open by IP, trusted networks only\n' "$LAN_IP" "$PORT"
      read -r -p "> " choice
      [[ "$choice" != 2 ]] || BIND=0.0.0.0
    fi
  fi
fi
APPS="${CFP_APPS:-$(env_value CFP_APPS)}"
TZ_NAME="$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)"
umask 077
cat > .env <<EOF
CFP_ROOT=$ROOT
CFP_PREFIX=$PREFIX
CFP_BIND=$BIND
CFP_PORT=$PORT
CFP_APPS=$APPS
TZ=${TZ_NAME:-UTC}
CFP_SERVER_NAME=$(hostname -s)
EOF
umask 022
chmod +x cfp install.sh upgrade.sh uninstall.sh

say "Dựng trang quản lý / Building the panel"
docker network inspect "${PREFIX}_edge" >/dev/null 2>&1 || docker network create "${PREFIX}_edge" >/dev/null
docker compose -p "${PREFIX}-panel" up -d --build --force-recreate --wait

if ./cfp is-setup; then
  say "Đã cài trước đó: sao lưu rồi áp dụng phiên bản hiện tại / Existing install: backup, then apply"
  ./cfp update
fi

# Upgrade notice: remember what is installed, check daily, and let the panel ask for an install.
if [[ -d .git ]] && command -v git >/dev/null; then
  (umask 077; mkdir -p config/update)
  git rev-parse HEAD > config/update/installed
  if [[ -d /run/systemd/system ]]; then
    unit() { printf '%b' "$2" > "/etc/systemd/system/$PREFIX-$1"; }
    run="[Service]\nType=oneshot\nEnvironment=HOME=/root\nExecStart=$ROOT/upgrade.sh"
    unit upgrade.service "[Unit]\nDescription=CF Docker Panel upgrade requested in the panel\n$run request\n"
    unit upgrade.path "[Path]\nPathExists=$ROOT/config/update/request\n[Install]\nWantedBy=paths.target\n"
    unit upgrade-check.service "[Unit]\nDescription=CF Docker Panel upgrade check\n$run check\n"
    unit upgrade-check.timer "[Timer]\nOnBootSec=5min\nOnUnitActiveSec=1d\nRandomizedDelaySec=10min\n[Install]\nWantedBy=timers.target\n"
    systemctl daemon-reload
    systemctl enable --now "$PREFIX-upgrade.path" "$PREFIX-upgrade-check.timer" >/dev/null 2>&1 \
      || echo "Không bật được kiểm tra bản mới / Could not enable the upgrade check"
  fi
fi

if [[ "$BIND" == 127.0.0.1 ]]; then
  URL="https://localhost:$PORT"
  ssh_port="$(sshd -T 2>/dev/null | sed -n 's/^port //p' | head -n1 || true)"
  printf '\nTừ máy của bạn, mở SSH tunnel / From your computer, open an SSH tunnel:\n  ssh -p %s -L %s:127.0.0.1:%s %s@%s\n' \
    "${ssh_port:-22}" "$PORT" "$PORT" "${SUDO_USER:-root}" "${LAN_IP:-SERVER_IP}"
  echo "Muốn mở thẳng bằng IP (mạng tin cậy)? Chạy lúc nào cũng được / Open by IP instead, any time:  sudo CFP_BIND=0.0.0.0 $ROOT/install.sh"
else
  URL="https://${LAN_IP:-SERVER_IP}:$PORT"
fi
say "Trang quản lý / Panel: $URL"
echo "Trình duyệt sẽ cảnh báo chứng chỉ tự ký; đối chiếu dấu vân tay / Self-signed certificate; compare the fingerprint:"
docker compose -p "${PREFIX}-panel" logs panel 2>/dev/null | grep -o 'TLS SHA-256:.*' | tail -n1

if ! ./cfp is-setup; then
  code="$(./cfp code)"
  [[ "$code" == "-" ]] || echo "Mã cài đặt / Setup code: $code"
  # CFP_SETUP is set when "cfp setup" already asked.
  if [[ -t 0 && -z "${CFP_SETUP:-}" ]]; then
    printf '\n[1] Cài trên web / Set up in the browser (Enter)\n[2] Cài ngay tại terminal / Set up here\n'
    read -r -p "> " choice
    if [[ "$choice" == 2 ]]; then ./cfp setup --terminal; fi
  fi
fi
