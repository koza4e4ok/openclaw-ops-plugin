# Shared by apply-config.sh and rollback.sh; oc-remote.sh puts it next to the script in $OC_TMP.

unit="${OPENCLAW_GATEWAY_UNIT:-openclaw-gateway}"
live="$OPENCLAW_STATE_DIR/openclaw.json"

avail_mb() { awk '/^MemAvailable:/ {print int($2/1024)}' "${OC_MEMINFO:-/proc/meminfo}"; }

require_unit() {
  systemctl --user cat "$unit" >/dev/null 2>&1 || {
    echo "$1: no systemd user unit '$unit'; run preflight.sh and set OPENCLAW_GATEWAY_UNIT" >&2
    exit 2
  }
}

require_mem() {
  local avail
  avail=$(avail_mb)
  echo "MemAvailable: ${avail} MB"
  if (( avail < MIN_FREE_MB )) && [[ "${FORCE_LOW_MEM:-0}" != "1" ]]; then
    echo "$1: below MIN_FREE_MB=$MIN_FREE_MB; rerun with FORCE_LOW_MEM=1 to restart anyway" >&2
    exit 3
  fi
}

require_valid() {
  local rc=0
  OPENCLAW_CONFIG_PATH="$2" openclaw config validate > "$OC_TMP/validate.log" 2>&1 || rc=$?
  if (( rc != 0 )); then
    echo "$1: $2 does not validate (exit $rc):" >&2
    tail -n 20 "$OC_TMP/validate.log" >&2
    exit 1
  fi
}

# Waits for /readyz. "active" only means the process started; a small VPS needs minutes more.
wait_ready() {
  python3 - "$live" "${READY_TIMEOUT:-300}" <<'PY'
import json
import sys
import time
import urllib.error
import urllib.request

with open(sys.argv[1]) as f:
    port = json.load(f).get("gateway", {}).get("port", 18789)
start = time.monotonic()
while True:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/readyz", timeout=5):
            print(f"ready after {int(time.monotonic() - start)} s")
            sys.exit(0)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print("no /readyz endpoint in this OpenClaw version; readiness not checked")
            sys.exit(0)
    except OSError:
        pass
    if time.monotonic() - start >= float(sys.argv[2]):
        print(f"NOT READY after {sys.argv[2]} s")
        sys.exit(1)
    time.sleep(2)
PY
}

# Restarts the gateway and reports on the new process only. Returns 1 if it is not active and ready.
restart_gateway() {
  local state ready rc=0 invocation
  systemctl --user restart "$unit" || true
  ready=$(wait_ready) || rc=1
  state=$(systemctl --user is-active "$unit" || true)
  [[ "$state" == "active" ]] || rc=1
  echo "gateway: $state, $ready"
  invocation=$(systemctl --user show "$unit" -p InvocationID --value)
  echo "== warnings/errors since this restart"
  journalctl --user "_SYSTEMD_INVOCATION_ID=$invocation" --no-pager -o cat 2>/dev/null \
    | grep -iE 'error|warn|fail|invalid' | grep -viE 'final reply|assistant:' | tail -n 15 || true
  echo "MemAvailable after restart: $(avail_mb) MB"
  echo "Startup checks can keep replies slow for about 10 more minutes on a small VPS."
  return "$rc"
}
