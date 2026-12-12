# Restore a config backup made by apply-config.sh and restart the gateway.
#   rollback.sh <backup-path>
set -euo pipefail

unit="${OPENCLAW_GATEWAY_UNIT:-openclaw-gateway}"

backup="${1:?usage: rollback.sh <backup-path>}"
live="$OPENCLAW_STATE_DIR/openclaw.json"
case "$(realpath "$backup")" in
  "$OPENCLAW_STATE_DIR"/openclaw.json.bak-*) ;;
  *) echo "rollback: backup must be $OPENCLAW_STATE_DIR/openclaw.json.bak-*" >&2; exit 2 ;;
esac

cp -p "$live" "$live.pre-rollback-$(date +%Y%m%d-%H%M%S)"
cat "$backup" > "$live"
systemctl --user restart "$unit"
sleep 5
echo "gateway: $(systemctl --user is-active "$unit" || true)"
