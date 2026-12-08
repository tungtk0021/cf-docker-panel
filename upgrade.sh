#!/usr/bin/env bash
# Look for a newer version of this project and install it only when asked.
#   sudo ./upgrade.sh          ask: download (or skip / later), then install or later
#   sudo ./upgrade.sh check    only record whether something newer exists
#   sudo ./upgrade.sh apply    install without asking
#   sudo ./upgrade.sh request  do what the web panel asked for (used by systemd)
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
DIR="$ROOT/config/update"
export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes -o ConnectTimeout=15}"

die() { printf 'LỖI / ERROR: %s\n' "$*" >&2; exit 1; }
put() { printf '%s\n' "$2" > "$DIR/$1"; }

# Sets AVAILABLE, LATEST, VERSION and writes status + notes for the panel.
check() {
  local current error=""
  AVAILABLE=0 LATEST="" VERSION=""
  if ! git rev-parse -q --verify '@{upstream}' >/dev/null 2>&1; then
    error="Nhánh hiện tại không theo dõi nhánh nào / The current branch has no upstream"
  elif ! error="$(git fetch -q 2>&1)"; then
    error="$(tail -n1 <<<"$error")"
  else
    error=""
    LATEST="$(git rev-parse '@{upstream}')"
    # "installed" is written by install.sh, so a pull without an install still counts.
    current="$(cat "$DIR/installed" 2>/dev/null || true)"
    git cat-file -e "${current:-none}^{commit}" 2>/dev/null || current="$(git rev-parse HEAD)"
    git merge-base --is-ancestor "$LATEST" "$current" || AVAILABLE=1
    VERSION="$(git show "$LATEST:VERSION" 2>/dev/null | head -n1 || true)"
    git log --no-merges --max-count=15 --format=%s "$current..$LATEST" > "$DIR/notes"
  fi
  printf 'available=%s\nlatest=%s\nversion=%s\nchecked_at=%s\nerror=%s\n' \
    "$AVAILABLE" "$LATEST" "$VERSION" "$(date +%s)" "$error" > "$DIR/status"
  [[ -z "$error" ]] || { printf 'Không kiểm tra được / Check failed: %s\n' "$error" >&2; return 1; }
}

# Download the newer code without installing it.
pull() {
  if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
    put result failed
    die "Mã nguồn có sửa đổi chưa commit / The code has local changes (git status)"
  fi
  if [[ -f config/.lock ]] && ! flock -n config/.lock true; then
    put result failed
    die "Trang quản lý đang bận / The panel is busy, try again later"
  fi
  if ! git merge -q --ff-only '@{upstream}'; then
    put result failed
    die "Không tải được bản mới / Could not download the new version"
  fi
}

install_pulled() {
  put result running
  if ! bash ./install.sh </dev/null; then
    put result failed
    die "Nâng cấp lỗi, xem thông báo ở trên rồi chạy lại / Upgrade failed, fix it and run again"
  fi
  put result ok
  put status "$(printf 'available=0\nlatest=%s\nversion=%s\nchecked_at=%s\nerror=' "$LATEST" "$VERSION" "$(date +%s)")"
  rm -f "$DIR/skip" "$DIR/later" "$DIR/notes"
}

apply() {
  check || { put result failed; return 1; }
  if (( ! AVAILABLE )); then put result ok; echo "Đang là bản mới nhất / Already up to date"; return 0; fi
  put result running
  pull
  install_pulled
}

later() {
  put later "$(( $(date +%s) + 86400 ))"
  echo "Sẽ nhắc lại sau 24 giờ / Will remind you in 24 hours"
}

ask() {
  check || return 1
  if (( ! AVAILABLE )); then echo "Đang là bản mới nhất / Already up to date"; return 0; fi
  printf '\nCó bản mới / New version: %s (%s)\n' "${VERSION:-?}" "${LATEST:0:7}"
  sed 's/^/  - /' "$DIR/notes"
  [[ -t 0 ]] || { echo "Cài bằng / Install with: sudo ./upgrade.sh apply"; return 0; }
  local choice
  # Step 1: download. Skipped when the code is already here but not installed.
  if git merge-base --is-ancestor "$LATEST" HEAD; then
    printf '\nMã mới đã tải về, chưa cài / The new code is downloaded but not installed\n'
  else
    printf '\n[1] Tải bản mới về / Download it\n[2] Bỏ qua bản này / Skip this version\n[3] Xem lại sau / Later (Enter)\n'
    read -r -p "> " choice
    case "$choice" in
      1) pull; echo "Đã tải về / Downloaded" ;;
      2) put skip "$LATEST"; echo "Đã bỏ qua / Skipped"; return 0 ;;
      *) later; return 0 ;;
    esac
  fi
  # Step 2: install.
  printf '\n[1] Cài ngay / Install now\n[2] Cài sau / Install later (Enter)\n'
  read -r -p "> " choice
  case "$choice" in
    1) install_pulled ;;
    *) later ;;
  esac
}

# Everything is inside functions, so bash has read the whole file before git replaces it.
main() {
  local action="${1:-ask}" wanted=""
  [[ $EUID -eq 0 ]] || die "Chạy bằng sudo / Run with sudo"
  cd "$ROOT"
  [[ -d .git ]] || die "Thư mục này không phải bản clone git / Not a git clone"
  umask 077
  mkdir -p "$DIR"
  umask 022
  if [[ "$action" == request ]]; then
    # Remove first: systemd starts us again for as long as the file exists.
    wanted="$(head -n1 "$DIR/request" 2>/dev/null || true)"
    rm -f "$DIR/request"
    case "$wanted" in check|apply) action="$wanted" ;; *) return 0 ;; esac
  fi
  exec 9>"$DIR/.lock"
  # An install waits for a running check instead of being dropped.
  flock -w "$([[ "$action" == apply ]] && echo 120 || echo 0)" 9 || { echo "Đang có lượt nâng cấp khác / Another upgrade is running"; return 0; }
  case "$action" in
    ask|check|apply) "$action" ;;
    *) die "upgrade.sh [check|apply]" ;;
  esac
}

main "$@"; exit
