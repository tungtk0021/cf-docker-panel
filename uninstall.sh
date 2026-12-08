#!/usr/bin/env bash
# Remove single services or the whole install. Nothing is deleted without a ticked confirmation or --yes.
#   sudo ./uninstall.sh                   tick what to remove, then confirm
#   --service <id>     remove one service (repeatable)
#   --all              remove the panel and every service
#   --delete-data      also delete the data of what is removed (with --all: config/, data/, backups/, .env)
#   --images           also delete the Docker images of what is removed
#   --remove-code      also delete this folder (implies --all --delete-data)
#   --purge            --all --delete-data --images --remove-code
#   --keep-cloudflare  with --all: leave the tunnel, DNS and Access alone
#   --yes              no questions (without a selection: same as --all)
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
UNITS="${CFP_UNIT_DIR:-/etc/systemd/system}"
LABEL=() ON=()

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'LỖI / ERROR: %s\n' "$*" >&2; exit 1; }
panel_cli() { docker compose -p "$PREFIX-panel" run --rm --no-deps -T panel python -m panel.cli "$@"; }

# Tick boxes over LABEL/ON. Returns 1 when the user quits.
checklist() {
  local reply i
  while true; do
    printf '\n%s\n' "$1"
    for i in "${!LABEL[@]}"; do
      if (( ON[i] )); then printf '  [x] %s. %s\n' "$((i + 1))" "${LABEL[i]}"
      else printf '  [ ] %s. %s\n' "$((i + 1))" "${LABEL[i]}"; fi
    done
    echo "Gõ số để tick/bỏ tick, a = tất cả, Enter = tiếp tục, q = thoát"
    echo "Type numbers to tick/untick, a = all, Enter = continue, q = quit"
    read -r -p "> " reply || return 1
    case "$reply" in
      "") return 0 ;;
      q) return 1 ;;
      a) for i in "${!ON[@]}"; do ON[i]=1; done ;;
      *) for i in ${reply//[!0-9]/ }; do
           i=$((10#$i - 1))
           if (( i >= 0 && i < ${#ON[@]} )); then ON[i]=$((1 - ON[i])); fi
         done ;;
    esac
  done
}

# Images used by the containers of one compose project.
images_of() { docker ps -a --filter "label=com.docker.compose.project=$PREFIX-$1" --format '{{.Image}}'; }

remove_images() {
  local image
  for image in "$@"; do
    if docker image rm "$image" >/dev/null 2>&1; then echo " • $image"
    else echo " • giữ / kept: $image (còn nơi khác dùng hoặc đã xóa / in use or already gone)"; fi
  done
}

main() {
  local yes=0 all=0 wipe=0 images=0 code=0 keep_cf=0 name id label ids i n
  local services=() installed=() names=() found=() data_flag=()
  while (( $# )); do
    case "$1" in
      --yes) yes=1 ;;
      --all) all=1 ;;
      --delete-data) wipe=1 ;;
      --images) images=1 ;;
      --remove-code) code=1 ;;
      --purge) all=1 wipe=1 images=1 code=1 ;;
      --keep-cloudflare) keep_cf=1 ;;
      --service) [[ "${2:-}" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die "--service <id>"; services+=("$2"); shift ;;
      *) die "uninstall [--service <id>] [--all] [--delete-data] [--images] [--remove-code] [--purge] [--keep-cloudflare] [--yes]" ;;
    esac
    shift
  done
  [[ $EUID -eq 0 ]] || die "Chạy bằng sudo / Run with sudo"
  cd "$ROOT"
  [[ -f .env ]] || die "Chưa cài ở thư mục này / Nothing is installed from this folder"
  PREFIX="$(sed -n 's/^CFP_PREFIX=//p' .env)"
  [[ "$PREFIX" =~ ^[A-Za-z0-9_-]+$ ]] || die ".env: CFP_PREFIX"
  docker info >/dev/null 2>&1 || die "Docker chưa chạy / Docker is not running"
  (( yes )) || [[ -t 0 ]] || die "Không có terminal, thêm --yes / No terminal, add --yes"

  while IFS=$'\t' read -r id label; do
    [[ -n "$id" && -n "$label" ]] || continue  # ignore anything that is not "id<TAB>name"
    installed+=("$id"); names+=("$label")
  done < <(panel_cli installed 2>/dev/null </dev/null || true)

  if (( ! all && ! code && ${#services[@]} == 0 )); then
    if (( yes )); then
      all=1
    else
      n=${#installed[@]}
      for i in "${!installed[@]}"; do LABEL+=("Dịch vụ / Service: ${names[i]}"); ON+=(0); done
      LABEL+=("TOÀN BỘ: panel và mọi dịch vụ / EVERYTHING: panel and all services"
              "Gỡ tunnel, DNS, Access trên Cloudflare (khi gỡ toàn bộ) / Clean up Cloudflare (with everything)"
              "Xóa VĨNH VIỄN dữ liệu của mục đã chọn / Delete their data FOR GOOD"
              "Xóa Docker image của mục đã chọn / Delete their Docker images"
              "Xóa thư mục mã nguồn $ROOT, gồm cả dữ liệu và bản sao lưu / Delete the code folder, data and backups included")
      ON+=(0 $((1 - keep_cf)) "$wipe" "$images" 0)
      checklist "Chọn mục cần gỡ / Choose what to remove" || { echo "Đã hủy / Cancelled"; return 0; }
      for i in "${!installed[@]}"; do
        if (( ON[i] )); then services+=("${installed[i]}"); fi
      done
      all=${ON[n]} keep_cf=$((1 - ON[n + 1])) wipe=${ON[n + 2]} images=${ON[n + 3]} code=${ON[n + 4]}
    fi
  fi
  if (( code )); then all=1 wipe=1; fi
  if (( ! all && ${#services[@]} == 0 )); then echo "Chưa chọn gì / Nothing selected"; return 0; fi
  if (( ! all )); then
    for id in "${services[@]}"; do
      [[ " ${installed[*]-} " == *" $id "* ]] || die "Chưa cài dịch vụ / Not an installed service: $id"
    done
  fi

  echo; echo "Sẽ thực hiện / This will:"
  if (( all )); then
    echo "  - gỡ panel và mọi dịch vụ / remove the panel and every service"
    if (( keep_cf )); then echo "  - GIỮ tunnel, DNS, Access trên Cloudflare / keep Cloudflare as it is"
    else echo "  - xóa tunnel, DNS, Access trên Cloudflare / delete them on Cloudflare"; fi
  else
    echo "  - gỡ dịch vụ và tên miền của nó / remove these services and their domains: ${services[*]}"
  fi
  if (( wipe )); then echo "  - XÓA VĨNH VIỄN dữ liệu / DELETE data for good"
  else echo "  - giữ dữ liệu / keep the data"; fi
  if (( images )); then echo "  - xóa Docker image / delete Docker images"; fi
  if (( code )); then echo "  - xóa thư mục / delete the folder $ROOT"; fi

  if (( ! yes )); then
    LABEL=("Tôi xác nhận thực hiện các việc trên / I confirm the above") ON=(0)
    if (( wipe )); then LABEL+=("Tôi hiểu dữ liệu đã xóa không khôi phục được / Deleted data cannot be recovered"); ON+=(0); fi
    checklist "Xác nhận / Confirm" || { echo "Đã hủy / Cancelled"; return 0; }
    for i in "${!ON[@]}"; do
      if (( ! ON[i] )); then echo "Chưa tick đủ, không gỡ gì / Not all ticked, nothing was removed"; return 0; fi
    done
  fi

  if (( ! all )); then
    if (( wipe )); then data_flag=(--delete-data); fi
    for id in "${services[@]}"; do
      say "$id"
      mapfile -t found < <(images_of "$id")
      panel_cli remove "$id" "${data_flag[@]}" </dev/null \
        || die "Chưa gỡ được $id, xem thông báo ở trên / Could not remove $id, see above"
      if (( images && ${#found[@]} )); then remove_images "${found[@]}"; fi
    done
    say "Đã gỡ xong / Done"
    return 0
  fi

  # First, while the panel image and the saved token are still there.
  if (( ! keep_cf )); then
    say "Cloudflare"
    panel_cli remove-cloudflare </dev/null \
      || die "Chưa gỡ được trên Cloudflare, chưa xóa gì ở máy này. Sửa lỗi rồi chạy lại, hoặc thêm --keep-cloudflare.
  Cloudflare cleanup failed, nothing was removed here. Fix it and run again, or add --keep-cloudflare."
  fi

  say "Lịch kiểm tra bản mới / Upgrade check"
  if command -v systemctl >/dev/null; then
    systemctl disable --now "$PREFIX-upgrade.path" "$PREFIX-upgrade-check.timer" >/dev/null 2>&1 || true
  fi
  rm -f "${UNITS:?}/${PREFIX:?}-upgrade.service" "${UNITS:?}/${PREFIX:?}-upgrade.path" \
    "${UNITS:?}/${PREFIX:?}-upgrade-check.service" "${UNITS:?}/${PREFIX:?}-upgrade-check.timer"
  command -v systemctl >/dev/null && systemctl daemon-reload >/dev/null 2>&1 || true

  say "Container"
  found=()
  for name in panel apps/*/ config/apps/*/; do
    name="${name%/}"; name="${name##*/}"
    [[ "$name" != "*" ]] || continue
    if (( images )) && [[ "$name" != panel ]]; then
      while read -r id; do [[ -z "$id" ]] || found+=("$id"); done < <(images_of "$name")
    fi
    ids="$(docker ps -aq --filter "label=com.docker.compose.project=$PREFIX-$name")"
    [[ -z "$ids" ]] || docker rm -f $ids >/dev/null
  done
  docker network rm "${PREFIX}_edge" >/dev/null 2>&1 \
    || echo "Giữ mạng ${PREFIX}_edge (còn container khác dùng) / Network kept, still in use or already gone"
  docker image rm cf-docker-panel:local >/dev/null 2>&1 || true
  if (( ${#found[@]} )); then say "Image"; remove_images "${found[@]}"; fi

  if (( code )); then
    [[ -f "$ROOT/compose.yaml" && -f "$ROOT/install.sh" && "$ROOT" != / ]] || die "Không xóa / Refusing to delete $ROOT"
    say "Xóa thư mục / Deleting $ROOT"
    cd /
    rm -rf -- "${ROOT:?}"
  elif (( wipe )); then
    say "Xóa dữ liệu / Deleting data"
    rm -rf -- "${ROOT:?}/config" "${ROOT:?}/data" "${ROOT:?}/backups" "${ROOT:?}/.env"
  fi

  say "Đã gỡ xong / Uninstalled"
  if (( ! wipe )); then
    echo "Còn giữ / Kept: $ROOT/{config,data,backups}. Cài lại / Reinstall: sudo $ROOT/install.sh"
  fi
  if (( code )); then echo "Docker vẫn còn / Docker itself remains."
  else echo "Docker và mã nguồn vẫn còn / Docker and the code remain."; fi
}

main "$@"; exit
