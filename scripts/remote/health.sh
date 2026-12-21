# Read-only health report for the OpenClaw VM. Run with --as-root.
#   health.sh [--deep]
# --deep also runs the per-agent session DB check (starts the openclaw CLI once per agent,
# so it needs spare RAM and is skipped below MIN_FREE_MB).
set -uo pipefail

unit="${OPENCLAW_GATEWAY_UNIT:-openclaw-gateway}"

uid=$(id -u "$OPENCLAW_USER")
u() { sudo -u "$OPENCLAW_USER" -H env XDG_RUNTIME_DIR="/run/user/$uid" "$@"; }
section() { printf '\n== %s\n' "$1"; }
avail_mb() { awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo; }

section "host"
uptime
free -m
df -h / | tail -n 1

section "gateway"
u systemctl --user show "$unit" -p ActiveState,SubState,ActiveEnterTimestamp,NRestarts,MainPID --no-pager
pid=$(u systemctl --user show "$unit" -p MainPID --value)
[[ "$pid" =~ ^[1-9][0-9]*$ ]] && ps -o rss=,etime= -p "$pid" | awk '{printf "gateway RSS: %d MB, running for %s\n", $1/1024, $2}'

journal() { journalctl _SYSTEMD_USER_UNIT="$unit.service" _UID="$uid" --since "-24h" --no-pager -o cat 2>/dev/null; }

section "gateway journal, last 24h"
journal \
  | grep -oiE 'heap out of memory|FATAL ERROR|database is locked|checkpoint expired|no such column|integrity check timed out|ECONNRESET|status=(402|429|5[0-9]{2})|credits are depleted|spending cap|rate-limit retry wait' \
  | tr '[:upper:]' '[:lower:]' | sort | uniq -c | sort -rn || true
echo "(counts only; no message content shown)"

section "answered by a fallback model, last 24h"
journal | python3 -c '
import collections, re, sys

pattern = re.compile(r"decision=candidate_succeeded requested=([^\s@]+)\S* candidate=([^\s@]+)")
stamp = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d")
counts, last = collections.Counter(), {}
for line in sys.stdin:
    m = pattern.search(line)
    if m and m[1] != m[2]:
        counts[m.groups()] += 1
        t = stamp.match(line)
        last[m.groups()] = t[0] if t else "?"
for (wanted, used), n in counts.most_common():
    print(f"{n:5d}  {wanted} -> {used}  (last {last[wanted, used]})")
if not counts:
    print("none")
'

section "failed units"
u systemctl --user list-units --failed --no-legend --no-pager || true
systemctl list-units --failed --no-legend --no-pager || true

section "timers (user)"
u systemctl --user list-timers --no-pager

section "last runs"
for svc in openclaw-backup openclaw-health openclaw-cost openclaw-eval; do
  u systemctl --user show "$svc.service" -p Result,ExecMainExitTimestamp --no-pager 2>/dev/null \
    | paste -sd' ' | sed "s/^/$svc: /"
done

section "agents"
python3 - "$OPENCLAW_STATE_DIR" <<'PY'
import json, os, sys

home = sys.argv[1]
agents = json.load(open(os.path.join(home, "openclaw.json"))).get("agents", {})
default_ws = agents.get("defaults", {}).get("workspace", "")
entries = agents.get("entries", {})
state_dir = os.path.join(home, "agents")
dirs = sorted(d for d in os.listdir(state_dir) if os.path.isdir(os.path.join(state_dir, d))) if os.path.isdir(state_dir) else []
for aid in sorted(set(dirs) | set(entries)):
    if aid not in entries:
        print(f"{aid:<20} (dir only, not in config)")
        continue
    db = os.path.join(state_dir, aid, "agent", "openclaw-agent.sqlite")
    size = f"{os.path.getsize(db) // (1024 * 1024):4d}" if os.path.isfile(db) else "   -"
    ws = entries[aid].get("workspace") or default_ws
    print(f"{aid:<20} db {size} MB  workspace {'ok' if os.path.isdir(ws) else 'MISSING'}")

print("\n== housekeeping")
backups = [f for f in os.listdir(home) if f.startswith(("openclaw.json.bak", "openclaw.json.pre-rollback"))]
staging = os.path.join(home, "staging")
print(f"config backups: {len(backups)}")
print(f"staged configs: {sum(f.endswith('.json') for f in os.listdir(staging)) if os.path.isdir(staging) else 0}")
PY

if [[ "${1:-}" == "--deep" ]]; then
  section "session DB check (deep)"
  mapfile -t configured < <(python3 -c 'import json, sys; print("\n".join(json.load(open(sys.argv[1])).get("agents", {}).get("entries", {})))' "$OPENCLAW_STATE_DIR/openclaw.json")
  for a in "${configured[@]}"; do
    if (( $(avail_mb) < MIN_FREE_MB )); then
      echo "skipped from $a on: MemAvailable $(avail_mb) MB < $MIN_FREE_MB"
      break
    fi
    printf '%s: ' "$a"
    (cd "$(getent passwd "$OPENCLAW_USER" | cut -d: -f6)" && u timeout 180 openclaw doctor --session-sqlite inspect --session-sqlite-agent "$a" 2>&1 | tail -n 3 | paste -sd' ')
  done
fi
exit 0
