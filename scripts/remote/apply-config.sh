# Swap a validated staged config in and restart the gateway.
#   apply-config.sh [--no-base-check] <staged-path>
# Refuses if the live config changed since staging (hash in <staged-path>.base), backs up the
# live config, refuses below MIN_FREE_MB unless FORCE_LOW_MEM=1, waits until the gateway is
# ready and prints the undo command.
set -euo pipefail
# shellcheck source=scripts/remote/lib/gateway.sh
source "$OC_TMP/gateway.sh"

base_check=1
[[ "${1:-}" == "--no-base-check" ]] && { base_check=0; shift; }
staged="${1:?usage: apply-config.sh [--no-base-check] <staged-path>}"

require_unit apply-config
case "$(realpath "$staged")" in
  "$OPENCLAW_STATE_DIR"/staging/openclaw.*.json) ;;
  *) echo "apply-config: staged file must be under $OPENCLAW_STATE_DIR/staging/" >&2; exit 2 ;;
esac

check_base() {
  (( base_check )) || return 0
  if [[ ! -f "$staged.base" ]]; then
    echo "apply-config: $staged.base is missing, so changes made to the live config since staging can't be detected; stage again, or pass --no-base-check after comparing them" >&2
    exit 4
  fi
  if [[ "$(sha256sum < "$live" | cut -d' ' -f1)" != "$(cat "$staged.base")" ]]; then
    echo "apply-config: the live config changed since this file was staged; applying it would undo that change. Stage again." >&2
    exit 4
  fi
}

check_base
require_mem apply-config
require_valid apply-config "$staged"
check_base

backup="$live.bak-$(date +%Y%m%d-%H%M%S)"
cp -p "$live" "$backup"
cat "$staged" > "$live"
echo "backup: $backup"

rc=0
restart_gateway || rc=1
echo "undo: oc-remote.sh rollback.sh $backup   (shows the change; add --yes to apply it)"
exit "$rc"
