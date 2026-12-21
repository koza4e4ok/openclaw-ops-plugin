# Read-only check that this VM matches what the plugin assumes. Run as the gateway user.
#   preflight.sh
# Prints PASS / WARN / FAIL lines; exits 1 if anything FAILs. Starts no openclaw CLI.
set -uo pipefail

unit="${OPENCLAW_GATEWAY_UNIT:-openclaw-gateway}"
fails=0
pass() { echo "PASS  $*"; }
warn() { echo "WARN  $*"; }
fail() { echo "FAIL  $*"; fails=$((fails + 1)); }

if bin=$(command -v openclaw); then
  version=$(python3 - "$(readlink -f "$bin")" <<'PY'
import json, os, sys
d = os.path.dirname(sys.argv[1])
while d != "/":
    p = os.path.join(d, "package.json")
    if os.path.isfile(p):
        meta = json.load(open(p))
        if meta.get("name") == "openclaw":
            print(meta.get("version", "?"))
            break
    d = os.path.dirname(d)
else:
    print("?")
PY
)
  pass "openclaw CLI at $bin (version $version; plugin tested with 2026.10.x to 2026.12.16)"
else
  fail "openclaw CLI not on PATH for $(id -un)"
fi

if systemctl --user cat "$unit" >/dev/null 2>&1; then
  state=$(systemctl --user is-active "$unit" || true)
  if [[ "$state" == active ]]; then pass "systemd user unit $unit is active"; else warn "systemd user unit $unit is $state"; fi
else
  fail "no systemd user unit '$unit' for $(id -un); set OPENCLAW_GATEWAY_UNIT"
fi

python3 - "$OPENCLAW_STATE_DIR/openclaw.json" <<'PY'
import json, os, sys

path = sys.argv[1]
group = os.environ.get("TELEGRAM_GROUP_ID", "")
template = os.environ.get("TEMPLATE_AGENT", "main")
fails = 0


def out(level, msg):
    global fails
    fails += level == "FAIL"
    print(f"{level:5} {msg}")


try:
    c = json.load(open(path))
except (OSError, ValueError) as e:
    out("FAIL", f"cannot read {path}: {e.__class__.__name__}")
    sys.exit(1)
out("PASS", f"config readable: {path}")

entries = c.get("agents", {}).get("entries")
if isinstance(entries, dict) and entries:
    out("PASS", f"agents.entries has {len(entries)} agents")
else:
    out("FAIL", "agents.entries missing or empty")
    entries = {}

accounts = c.get("channels", {}).get("telegram", {}).get("accounts")
if isinstance(accounts, dict) and accounts:
    out("PASS", f"channels.telegram.accounts has {len(accounts)} bots")
    if not group:
        out("FAIL", "TELEGRAM_GROUP_ID is not set in config.env")
    elif any(group in (a.get("groups") or {}) for a in accounts.values()):
        out("PASS", f"group {group} is used by at least one bot")
    else:
        out("FAIL", f"group {group} is not in any bot's groups; check TELEGRAM_GROUP_ID")
else:
    out("FAIL", "channels.telegram.accounts missing; this plugin only supports Telegram multi-account setups")

if not isinstance(c.get("bindings"), list):
    out("WARN", "no bindings list; new agents add one")

if template in entries:
    ws = entries[template].get("workspace") or c["agents"].get("defaults", {}).get("workspace", "")
    agents_md = os.path.join(ws, "AGENTS.md")
    try:
        has = any(line.startswith("## First Run") for line in open(agents_md))
        out("PASS" if has else "WARN", f"template {template} AGENTS.md " + ("has" if has else "lacks") + " a '## First Run' section")
    except OSError:
        out("WARN", f"template {template} has no readable AGENTS.md at {agents_md}")
else:
    out("FAIL", f"TEMPLATE_AGENT '{template}' is not an agent in the config")
sys.exit(1 if fails else 0)
PY
(( $? == 0 )) || fails=$((fails + 1))

avail=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
if (( avail >= MIN_FREE_MB )); then pass "MemAvailable ${avail} MB"; else warn "MemAvailable ${avail} MB is below MIN_FREE_MB=$MIN_FREE_MB (CLI steps will need FORCE_LOW_MEM=1)"; fi

echo
if (( fails )); then echo "preflight: FAILED ($fails)"; exit 1; fi
echo "preflight: OK"
