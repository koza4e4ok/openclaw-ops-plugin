# Restore a config backup and restart the gateway.
#   rollback.sh <backup-path>         show which settings would change; changes nothing
#   rollback.sh --yes <backup-path>   restore it
# Takes the openclaw.json.bak-* files from apply-config.sh and the openclaw.json.pre-rollback-*
# copies this script makes, so a rollback can itself be undone.
set -euo pipefail
# shellcheck source=scripts/remote/lib/gateway.sh
source "$OC_TMP/gateway.sh"

yes=0
[[ "${1:-}" == "--yes" ]] && { yes=1; shift; }
backup="${1:?usage: rollback.sh [--yes] <backup-path>}"

case "$(realpath "$backup")" in
  "$live".bak-*|"$live".pre-rollback-*) ;;
  *) echo "rollback: backup must be $live.bak-* or $live.pre-rollback-*" >&2; exit 2 ;;
esac
[[ -f "$backup" ]] || { echo "rollback: no such file: $backup" >&2; exit 2; }

if cmp -s "$live" "$backup"; then
  echo "rollback: the live config already matches this backup; nothing to do"
  exit 0
fi

echo "== settings that change (names only; model settings with values)"
python3 - "$live" "$backup" <<'PY'
import json
import re
import sys
from typing import Any

MODEL = re.compile(r"^agents\.entries\.[^.]+\.(model\.(primary|fallbacks)|thinkingDefault)$")


def flatten(o: Any, path: str = "") -> dict[str, Any]:
    if isinstance(o, dict) and o:
        return {
            k2: v2
            for k, v in o.items()
            for k2, v2 in flatten(v, f"{path}.{k}" if path else k).items()
        }
    return {path: o}


live, backup = (flatten(json.load(open(p))) for p in sys.argv[1:3])
for key in sorted(live.keys() | backup.keys()):
    old, new = live.get(key), backup.get(key)
    if old == new and (key in live) == (key in backup):
        continue
    verb = "restore" if key not in live else "remove" if key not in backup else "change"
    detail = f": {json.dumps(old)} -> {json.dumps(new)}" if MODEL.match(key) else ""
    print(f"  {verb} {key}{detail}")
PY

if (( ! yes )); then
  echo "Nothing was changed. This restarts the gateway; to go ahead: oc-remote.sh rollback.sh --yes $backup"
  exit 0
fi

require_unit rollback
require_mem rollback
require_valid rollback "$backup"

saved="$live.pre-rollback-$(date +%Y%m%d-%H%M%S)"
cp -p "$live" "$saved"
cat "$backup" > "$live"
echo "saved the replaced config: $saved"

rc=0
restart_gateway || rc=1
echo "undo: oc-remote.sh rollback.sh $saved   (shows the change; add --yes to apply it)"
exit "$rc"
