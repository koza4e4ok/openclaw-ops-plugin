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

section "gateway journal, last 24h"
journalctl _SYSTEMD_USER_UNIT="$unit.service" _UID="$uid" --since "-24h" --no-pager -o cat 2>/dev/null \
  | grep -oiE 'heap out of memory|FATAL ERROR|database is locked|checkpoint expired|ECONNRESET|429|rate.?limit' \
  | sort | uniq -c | sort -rn || true
echo "(counts only; no message content shown)"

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
declare -A workspaces
while IFS=$'\t' read -r a w; do workspaces[$a]="$w"; done < <(python3 - "$OPENCLAW_HOME/openclaw.json" <<'PY'
import json, sys
agents = json.load(open(sys.argv[1])).get("agents", {})
default_ws = agents.get("defaults", {}).get("workspace", "")
for aid, e in agents.get("entries", {}).items():
    print(f"{aid}\t{e.get('workspace') or default_ws}")
PY
)
for d in "$OPENCLAW_HOME"/agents/*/; do
  a=$(basename "$d")
  [[ -n "${workspaces[$a]+x}" ]] || { printf '%-20s (dir only, not in config)\n' "$a"; continue; }
  db="$d/agent/openclaw-agent.sqlite"
  size=$([[ -f "$db" ]] && du -m "$db" | cut -f1 || echo "-")
  ws="${workspaces[$a]}"
  printf '%-20s db %4s MB  workspace %s\n' "$a" "$size" "$([[ -d "$ws" ]] && echo ok || echo MISSING)"
done

section "housekeeping"
echo "config backups: $(ls "$OPENCLAW_HOME"/openclaw.json.bak* 2>/dev/null | wc -l)"
echo "staged configs: $(ls "$OPENCLAW_HOME"/staging/ 2>/dev/null | wc -l)"

if [[ "${1:-}" == "--deep" ]]; then
  section "session DB check (deep)"
  for d in "$OPENCLAW_HOME"/agents/*/; do
    a=$(basename "$d")
    if (( $(avail_mb) < MIN_FREE_MB )); then
      echo "skipped from $a on: MemAvailable $(avail_mb) MB < $MIN_FREE_MB"
      break
    fi
    printf '%s: ' "$a"
    (cd ~"$OPENCLAW_USER" && u timeout 180 openclaw doctor --session-sqlite inspect --session-sqlite-agent "$a" 2>&1 | tail -n 3 | paste -sd' ')
  done
fi
exit 0
