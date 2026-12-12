#!/bin/bash
# Runs on the server itself (see panel/hostssh.py). No argument: print the SSH port.
# With a port: move sshd there, and put everything back if that does not work.
# SSH_DIR is only for testing: with another folder no service is reloaded.
set -euo pipefail
umask 022
D=${SSH_DIR:-/etc/ssh}
SSHD=/usr/sbin/sshd

die() { echo "$*" >&2; exit 1; }
ports() { local out; out=$("$SSHD" -T -f "$D/sshd_config") && awk '$1 == "port" {printf "%s ", $2}' <<<"$out"; }
listening() { [ -n "$(ss -Hltn "sport = :$1")" ]; }
apply() {
  [ "$D" = /etc/ssh ] || return 0
  systemctl daemon-reload &&
    systemctl try-restart ssh.socket && # Ubuntu 24.04 opens the port through a socket
    { systemctl try-reload-or-restart ssh || systemctl try-reload-or-restart sshd; }
}

[ -x "$SSHD" ] || die "no OpenSSH server on this machine"
mkdir -p /run/sshd
new=${1:-}
now=$(ports) || die "the current sshd configuration is not valid"
if [ -z "$new" ] || [ "$now" = "$new " ]; then
  echo "${now%% *}"
  exit 0
fi

[[ "$new" =~ ^[0-9]{2,5}$ ]] && { [ "$new" = 22 ] || { [ "$new" -ge 1024 ] && [ "$new" -le 65535 ]; }; } ||
  die "port must be 22 or 1024-65535"
if listening "$new"; then die "port $new is already in use"; fi
grep -qE "^Include[[:space:]]+$D/sshd_config\.d/" "$D/sshd_config" || die "sshd_config does not include sshd_config.d"

mkdir -p "$D/sshd_config.d"
old=$(mktemp -d)
cp -a "$D/sshd_config" "$D/sshd_config.d" "$old/"
restore() {
  cp -a "$old/sshd_config" "$D/"
  rm -rf "$D/sshd_config.d"
  cp -a "$old/sshd_config.d" "$D/"
}

printf 'Port %s\n' "$new" >"$D/sshd_config.d/10-port.conf"
# Port lines add up: the old ones must go, or the old port stays open
sed -i -E 's/^[[:space:]]*Port[[:space:]]+[0-9]+/#&/' "$D/sshd_config"

if ! "$SSHD" -t -f "$D/sshd_config" || [ "$(ports)" != "$new " ]; then
  restore
  die "the new configuration is not valid, kept port ${now%% *}"
fi
up() {
  [ "$D" = /etc/ssh ] || return 0
  for _ in 1 2 3 4 5; do
    if listening "$new"; then return 0; fi
    sleep 1
  done
  return 1
}
if ! apply || ! up; then
  restore
  apply || true
  die "sshd did not open port $new, kept port ${now%% *}"
fi
rm -rf "$old"
if [ "$D" = /etc/ssh ] && command -v ufw >/dev/null && [[ "$(ufw status)" == *"Status: active"* ]]; then
  ufw allow "$new/tcp" >/dev/null
fi
echo "$new"
