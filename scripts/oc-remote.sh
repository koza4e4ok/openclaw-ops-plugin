#!/usr/bin/env bash
# Runs a plugin script on the OpenClaw VM. The script, its arguments and any attachments
# travel over stdin, so no local value is ever interpolated into the remote command line.
#
#   oc-remote.sh [--as-root] [--attach NAME=PATH]... SCRIPT [ARGS...]
#   oc-remote.sh --print-secret-cmd SECRET_NAME
#
# SCRIPT is a path, or a file name under scripts/remote/. It runs as $OPENCLAW_USER unless
# --as-root is given. Attachments and the shared files in scripts/remote/lib/ land in "$OC_TMP" on
# the VM and are removed afterwards.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG="${OPENCLAW_OPS_CONFIG:-$HOME/.config/openclaw-ops/config.env}"

load_config() {
  [[ -f "$CONFIG" ]] || return 0
  local line key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
    [[ "$line" =~ ^([A-Z_][A-Z0-9_]*)=(.*)$ ]] || continue
    key="${BASH_REMATCH[1]}"
    val="${BASH_REMATCH[2]}"
    val="${val%\"}"; val="${val#\"}"; val="${val%\'}"; val="${val#\'}"
    # Before 0.4.2 the state dir was OPENCLAW_HOME, which the openclaw CLI reads as the dir containing .openclaw.
    [[ "$key" == OPENCLAW_HOME ]] && key=OPENCLAW_STATE_DIR
    [[ -n "${!key:-}" ]] || export "$key=$val"
  done < "$CONFIG"
}

die() { echo "oc-remote: $*" >&2; exit 2; }

load_config
: "${OPENCLAW_HOST:?set OPENCLAW_HOST (a Host alias from ~/.ssh/config) in $CONFIG or your shell}"
OPENCLAW_USER="${OPENCLAW_USER:-openclaw}"
OPENCLAW_STATE_DIR="${OPENCLAW_STATE_DIR:-/home/$OPENCLAW_USER/.openclaw}"
MIN_FREE_MB="${MIN_FREE_MB:-150}"
OPENCLAW_GATEWAY_UNIT="${OPENCLAW_GATEWAY_UNIT:-openclaw-gateway}"
BOT_STORE_PREFIX="${BOT_STORE_PREFIX:-TELEGRAM_BOT_TOKEN_}"

# The user, key and other connection options come from the user's ~/.ssh/config entry.
SSH=(ssh -o ConnectTimeout=15)

if [[ "${1:-}" == "--print-secret-cmd" ]]; then
  name="${2:-}"
  [[ "$name" =~ ^[A-Z][A-Z0-9_]{0,127}$ ]] || die "secret name must match ^[A-Z][A-Z0-9_]{0,127}\$"
  printf '%q ' "${SSH[@]}" -t "$OPENCLAW_HOST" sudo -u "$OPENCLAW_USER" -H openclaw secrets store set "$name"
  echo
  exit 0
fi

as_root=0
attach_names=()
attach_paths=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --as-root) as_root=1; shift ;;
    --attach)
      [[ "${2:-}" =~ ^([A-Za-z0-9_.-]+)=(.+)$ ]] || die "--attach expects NAME=PATH"
      [[ -f "${BASH_REMATCH[2]}" ]] || die "attachment not found: ${BASH_REMATCH[2]}"
      attach_names+=("${BASH_REMATCH[1]}")
      attach_paths+=("${BASH_REMATCH[2]}")
      shift 2 ;;
    --) shift; break ;;
    -*) die "unknown option $1" ;;
    *) break ;;
  esac
done

script="${1:-}"
[[ -n "$script" ]] || die "missing SCRIPT"
shift
[[ -f "$script" ]] || script="$HERE/remote/$script"
[[ -f "$script" ]] || die "script not found: $script"

case "$script" in
  *.py) interp=python3 ;;
  *.sh) interp=bash ;;
  *) die "SCRIPT must be .py or .sh" ;;
esac
sname="script.${script##*.}"

emit_file() {
  printf "base64 -d > \"\$OC_TMP/%s\" <<'__OC_EOF__'\n" "$1"
  base64 < "$2"
  printf '__OC_EOF__\n'
}

{
  echo 'set -euo pipefail'
  printf 'export OPENCLAW_USER=%q OPENCLAW_STATE_DIR=%q MIN_FREE_MB=%q FORCE_LOW_MEM=%q\n' \
    "$OPENCLAW_USER" "$OPENCLAW_STATE_DIR" "$MIN_FREE_MB" "${FORCE_LOW_MEM:-0}"
  printf 'export TELEGRAM_GROUP_ID=%q OWNER_NAME=%q TEMPLATE_AGENT=%q\n' \
    "${TELEGRAM_GROUP_ID:-}" "${OWNER_NAME:-}" "${TEMPLATE_AGENT:-main}"
  printf 'export OPENCLAW_GATEWAY_UNIT=%q BOT_STORE_PREFIX=%q OC_SCRIPT=%q\n' "$OPENCLAW_GATEWAY_UNIT" "$BOT_STORE_PREFIX" "$(basename "${script%.*}")"
  echo 'OC_TMP=$(mktemp -d /tmp/oc-ops.XXXXXX); export OC_TMP'
  echo 'trap '\''rm -rf "$OC_TMP"'\'' EXIT'
  for i in "${!attach_names[@]}"; do
    emit_file "${attach_names[$i]}" "${attach_paths[$i]}"
  done
  for lib in "$HERE"/remote/lib/*; do
    if [[ -f "$lib" ]]; then emit_file "${lib##*/}" "$lib"; fi
  done
  emit_file "$sname" "$script"
  echo 'chown -R "$OPENCLAW_USER": "$OC_TMP"; chmod 700 "$OC_TMP"'
  if [[ $# -gt 0 ]]; then
    printf 'set -- '; printf '%q ' "$@"; echo
  else
    echo 'set --'
  fi
  echo 'cd "$(getent passwd "$OPENCLAW_USER" | cut -d: -f6)"'
  if [[ $as_root -eq 1 ]]; then
    printf '%s "$OC_TMP/%s" "$@" </dev/null\n' "$interp" "$sname"
  else
    printf 'sudo -u "$OPENCLAW_USER" -H env OC_TMP="$OC_TMP" OPENCLAW_STATE_DIR="$OPENCLAW_STATE_DIR" MIN_FREE_MB="$MIN_FREE_MB" FORCE_LOW_MEM="$FORCE_LOW_MEM" TELEGRAM_GROUP_ID="$TELEGRAM_GROUP_ID" OWNER_NAME="$OWNER_NAME" TEMPLATE_AGENT="$TEMPLATE_AGENT" OPENCLAW_GATEWAY_UNIT="$OPENCLAW_GATEWAY_UNIT" BOT_STORE_PREFIX="$BOT_STORE_PREFIX" OC_SCRIPT="$OC_SCRIPT" XDG_RUNTIME_DIR="/run/user/$(id -u "$OPENCLAW_USER")" %s "$OC_TMP/%s" "$@" </dev/null\n' "$interp" "$sname"
  fi
} | "${SSH[@]}" -o BatchMode=yes "$OPENCLAW_HOST" bash -s
