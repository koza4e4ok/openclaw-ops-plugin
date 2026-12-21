"""Read-only, redacted view of the live OpenClaw config.

inspect.py summary         agents, models, Telegram accounts/topics, bindings, free RAM
inspect.py agent <id>      one agent's entry, Telegram account and bindings
inspect.py check-id <id>   exit 0 if <id> is free, 1 if taken
"""

import json
import os
import re
import sys
from typing import Any

HOME = os.environ.get("OPENCLAW_STATE_DIR", os.path.expanduser("~/.openclaw"))
CONFIG = os.path.join(HOME, "openclaw.json")
SECRET_KEY = re.compile(
    r"token|secret|password|apikey|api_key|private|credential", re.I
)
SECRET_VALUE = re.compile(
    r"^(sk-|xox|gh[pousr]_|github_pat_|AIza|ya29\.)|^\d{6,}:[A-Za-z0-9_-]{20,}$"
)


def redact(o: Any) -> Any:
    if isinstance(o, dict):
        if o.get("source") in ("store", "env", "file", "exec") and "id" in o:
            return {"source": o["source"], "id": o["id"]}
        return {
            k: "<redacted>"
            if SECRET_KEY.search(k) and not isinstance(v, (dict, list, bool))
            else redact(v)
            for k, v in o.items()
        }
    if isinstance(o, list):
        return [redact(x) for x in o]
    if isinstance(o, str) and SECRET_VALUE.search(o):
        return "<redacted>"
    return o


def mem_available_mb() -> int:
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return -1


def load() -> dict:
    with open(CONFIG) as f:
        return json.load(f)


def accounts(c: dict) -> dict:
    return c.get("channels", {}).get("telegram", {}).get("accounts", {})


def summary(c: dict) -> None:
    entries = c.get("agents", {}).get("entries", {})
    accs = accounts(c)
    group = os.environ.get("TELEGRAM_GROUP_ID", "")
    print(f"config: {CONFIG}")
    print(
        f"MemAvailable: {mem_available_mb()} MB (min for restart: {os.environ.get('MIN_FREE_MB', '150')})"
    )
    print(f"agents ({len(entries)}):")
    for aid, e in entries.items():
        acc_id = (
            "default"
            if aid
            == c.get("agents", {})
            .get("defaults", {})
            .get("systemAgent", {})
            .get("agentId")
            else aid
        )
        acc = accs.get(acc_id, {})
        groups = acc.get("groups", {})
        topics = (
            sorted(
                (groups.get(group) or next(iter(groups.values()), {}))
                .get("topics", {})
                .keys()
            )
            if groups
            else []
        )
        model = e.get("model", {})
        print(
            f"  - {aid}: {e.get('identity', {}).get('name', '?')} {e.get('identity', {}).get('emoji', '')}"
            f" | model {model.get('primary', '(default)')} -> {', '.join(model.get('fallbacks', [])) or '-'}"
            f" | tools {e.get('tools', {}).get('profile', '(default)')}"
            f" | telegram account {acc_id if acc else '-'} topics {','.join(topics) or '-'}"
        )
    print(f"telegram accounts: {', '.join(accs)}")
    print(f"bindings: {len(c.get('bindings', []))}")


def agent(c: dict, aid: str) -> None:
    entries = c.get("agents", {}).get("entries", {})
    if aid not in entries:
        print(f"no agent {aid!r}", file=sys.stderr)
        sys.exit(1)
    out = {
        "entry": entries[aid],
        "telegramAccount": accounts(c).get(aid),
        "bindings": [b for b in c.get("bindings", []) if b.get("agentId") == aid],
    }
    print(json.dumps(redact(out), indent=2, ensure_ascii=False))


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "summary"
    c = load()
    if mode == "summary":
        summary(c)
    elif mode == "agent" and len(sys.argv) == 3:
        agent(c, sys.argv[2])
    elif mode == "check-id" and len(sys.argv) == 3:
        aid = sys.argv[2]
        taken = aid in c.get("agents", {}).get("entries", {}) or aid in accounts(c)
        default_ws = c.get("agents", {}).get("defaults", {}).get("workspace")
        base = os.path.dirname(default_ws.rstrip("/")) if default_ws else HOME
        ws = os.path.join(base, f"workspace-{aid}")
        if taken or os.path.exists(ws):
            print(f"{aid}: taken (config entry or {ws} exists)")
            sys.exit(1)
        print(f"{aid}: free")
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
