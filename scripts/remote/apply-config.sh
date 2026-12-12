# Swap a validated staged config in and restart the gateway.
#   apply-config.sh <staged-path>
# Backs up the live config first, refuses below MIN_FREE_MB unless FORCE_LOW_MEM=1,
# and prints the rollback command.
set -euo pipefail

unit="${OPENCLAW_GATEWAY_UNIT:-openclaw-gateway}"

staged="${1:?usage: apply-config.sh <staged-path>}"
live="$OPENCLAW_STATE_DIR/openclaw.json"

systemctl --user cat "$unit" >/dev/null 2>&1 || {
  echo "apply-config: no systemd user unit '$unit'; run preflight.sh and set OPENCLAW_GATEWAY_UNIT" >&2
  exit 2
}

case "$(realpath "$staged")" in
  "$OPENCLAW_STATE_DIR"/staging/openclaw.*.json) ;;
  *) echo "apply-config: staged file must be under $OPENCLAW_STATE_DIR/staging/" >&2; exit 2 ;;
esac

avail=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
echo "MemAvailable: ${avail} MB"
if (( avail < MIN_FREE_MB )) && [[ "$FORCE_LOW_MEM" != "1" ]]; then
  echo "apply-config: below MIN_FREE_MB=$MIN_FREE_MB; rerun with FORCE_LOW_MEM=1 to restart anyway" >&2
  exit 3
fi

set +e
OPENCLAW_CONFIG_PATH="$staged" openclaw config validate > "$OC_TMP/validate.log" 2>&1
rc=$?
set -e
if (( rc != 0 )); then
  echo "apply-config: staged config no longer validates (exit $rc):" >&2
  tail -n 20 "$OC_TMP/validate.log" >&2
  exit 1
fi

backup="$live.bak-$(date +%Y%m%d-%H%M%S)"
cp -p "$live" "$backup"
cat "$staged" > "$live"
echo "backup: $backup"

systemctl --user restart "$unit"
for _ in $(seq 1 30); do
  systemctl --user is-active --quiet "$unit" && break
  sleep 2
done
state=$(systemctl --user is-active "$unit" || true)
echo "gateway: $state"
sleep 10
echo "== recent gateway warnings/errors"
journalctl --user -u "$unit" --since "-2min" --no-pager -o cat 2>/dev/null \
  | grep -iE 'error|warn|fail|invalid' | grep -viE 'final reply|assistant:' | tail -n 15 || true
awk '/^MemAvailable:/ {print "MemAvailable after restart: " int($2/1024) " MB"}' /proc/meminfo
echo "rollback: oc-remote.sh rollback.sh $backup"
[[ "$state" == "active" ]]
