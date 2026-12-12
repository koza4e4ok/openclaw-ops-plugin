# Create a new agent's workspace from the rendered tarball.
#   scaffold-workspace.sh <agent_id> [avatar-file-name]
#   (needs --attach workspace.tar=...; with an avatar name also --attach avatar=<image>)
# Appends the shared AGENTS.md sections (from "## First Run" on) of $TEMPLATE_AGENT,
# creates the agent dir and commits the workspace as its own git repo.
set -euo pipefail

aid="${1:?usage: scaffold-workspace.sh <agent_id>}"
[[ "$aid" =~ ^[a-z][a-z0-9_]{1,31}$ ]] || { echo "scaffold: bad agent id" >&2; exit 2; }
{ read -r ws; read -r tmpl_ws; } < <(python3 - "$OPENCLAW_STATE_DIR/openclaw.json" "$aid" "$TEMPLATE_AGENT" <<'PY'
import json, os, sys
c = json.load(open(sys.argv[1]))
agents = c.get("agents", {})
default_ws = agents.get("defaults", {}).get("workspace", "")
base = os.path.dirname(default_ws.rstrip("/")) if default_ws else os.environ["OPENCLAW_STATE_DIR"]
print(os.path.join(base, f"workspace-{sys.argv[2]}"))
print(agents.get("entries", {}).get(sys.argv[3], {}).get("workspace") or default_ws)
PY
)
[[ ! -e "$ws" ]] || { echo "scaffold: $ws already exists" >&2; exit 1; }
tmpl="$tmpl_ws/AGENTS.md"
[[ -f "$tmpl" ]] || { echo "scaffold: template $tmpl not found" >&2; exit 1; }

mkdir -p "$ws/avatars" "$ws/memory"
tar -xf "$OC_TMP/workspace.tar" -C "$ws"
if [[ -n "${2:-}" && -f "$OC_TMP/avatar" ]]; then
  [[ "$2" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "scaffold: bad avatar file name" >&2; exit 2; }
  cp "$OC_TMP/avatar" "$ws/avatars/$2"
fi
if grep -q '^## First Run' "$tmpl"; then
  sed -n '/^## First Run/,$p' "$tmpl" >> "$ws/AGENTS.md"
else
  echo "scaffold: warning: no '## First Run' section in $tmpl; AGENTS.md has only role and handoffs" >&2
fi

mkdir -p "$OPENCLAW_STATE_DIR/agents/$aid/sessions"
install -d -m 700 "$OPENCLAW_STATE_DIR/agents/$aid/agent"

git -C "$ws" init -q -b main
git -C "$ws" add -A
git -C "$ws" -c user.name=openclaw-ops -c user.email=openclaw-ops@localhost commit -q -m "Initial workspace for $aid"
echo "workspace: $ws"
ls -la "$ws"
