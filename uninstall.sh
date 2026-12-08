#!/usr/bin/env bash
# Remove what install.sh set up. Data and backups are kept unless you ask to delete them.
#   sudo ./uninstall.sh                     ask first
#   sudo ./uninstall.sh --yes               no questions
#   sudo ./uninstall.sh --delete-data       also delete config/, data/, backups/ and .env
#   sudo ./uninstall.sh --keep-cloudflare   leave the tunnel, DNS and Access alone
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
UNITS="${CFP_UNIT_DIR:-/etc/systemd/system}"

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'LỖI / ERROR: %s\n' "$*" >&2; exit 1; }

main() {
  local yes=0 wipe=0 keep_cf=0 answer prefix name ids arg
  for arg in "$@"; do
    case "$arg" in
      --yes) yes=1 ;;
      --delete-data) wipe=1 ;;
      --keep-cloudflare) keep_cf=1 ;;
      *) die "uninstall [--yes] [--delete-data] [--keep-cloudflare]" ;;
    esac
  done
  [[ $EUID -eq 0 ]] || die "Chạy bằng sudo / Run with sudo"
  cd "$ROOT"
  [[ -f .env ]] || die "Chưa cài ở thư mục này / Nothing is installed from this folder"
  prefix="$(sed -n 's/^CFP_PREFIX=//p' .env)"
  [[ "$prefix" =~ ^[A-Za-z0-9_-]+$ ]] || die ".env: CFP_PREFIX"
  docker info >/dev/null 2>&1 || die "Docker chưa chạy / Docker is not running"

  if (( ! yes )); then
    [[ -t 0 ]] || die "Không có terminal, thêm --yes / No terminal, add --yes"
    echo "Sẽ gỡ / This removes:"
    (( keep_cf )) || echo "  - tunnel, DNS, Access trên Cloudflare / on Cloudflare"
    echo "  - container, mạng, lịch kiểm tra bản mới / containers, network, upgrade check"
    read -r -p "Gõ yes để tiếp tục / Type yes to continue: " answer
    [[ "$answer" == yes ]] || { echo "Đã hủy / Cancelled"; return 0; }
    if (( ! wipe )); then
      echo "Dữ liệu và bản sao lưu được GIỮ LẠI. Muốn xóa vĩnh viễn thì gõ DELETE, giữ thì Enter."
      echo "Data and backups are KEPT. Type DELETE to erase them for good, or press Enter."
      read -r -p "> " answer
      [[ "$answer" != DELETE ]] || wipe=1
    fi
  fi

  # First, while the panel image and the saved token are still there.
  if (( ! keep_cf )); then
    say "Cloudflare"
    docker compose -p "$prefix-panel" run --rm --no-deps -T panel python -m panel.cli remove-cloudflare \
      || die "Chưa gỡ được trên Cloudflare, chưa xóa gì ở máy này. Sửa lỗi rồi chạy lại, hoặc thêm --keep-cloudflare.
  Cloudflare cleanup failed, nothing was removed here. Fix it and run again, or add --keep-cloudflare."
  fi

  say "Lịch kiểm tra bản mới / Upgrade check"
  if command -v systemctl >/dev/null; then
    systemctl disable --now "$prefix-upgrade.path" "$prefix-upgrade-check.timer" >/dev/null 2>&1 || true
  fi
  rm -f "$UNITS/$prefix-upgrade.service" "$UNITS/$prefix-upgrade.path" \
    "$UNITS/$prefix-upgrade-check.service" "$UNITS/$prefix-upgrade-check.timer"
  command -v systemctl >/dev/null && systemctl daemon-reload >/dev/null 2>&1 || true

  say "Container"
  for name in panel apps/*/ config/apps/*/; do
    name="${name%/}"; name="${name##*/}"
    [[ "$name" != "*" ]] || continue
    ids="$(docker ps -aq --filter "label=com.docker.compose.project=$prefix-$name")"
    [[ -z "$ids" ]] || docker rm -f $ids >/dev/null
  done
  docker network rm "${prefix}_edge" >/dev/null 2>&1 \
    || echo "Giữ mạng ${prefix}_edge (còn container khác dùng) / Network kept, still in use or already gone"
  docker image rm cf-docker-panel:local >/dev/null 2>&1 || true

  if (( wipe )); then
    say "Xóa dữ liệu / Deleting data"
    rm -rf -- "$ROOT/config" "$ROOT/data" "$ROOT/backups" "$ROOT/.env"
  fi

  say "Đã gỡ xong / Uninstalled"
  if (( ! wipe )); then
    echo "Còn giữ / Kept: $ROOT/{config,data,backups}. Cài lại / Reinstall: sudo $ROOT/install.sh"
  fi
  echo "Docker và mã nguồn vẫn còn. Xóa mã nguồn / Docker and the code remain. Remove the code: sudo rm -rf $ROOT"
}

main "$@"; exit
