#!/usr/bin/env python3
"""PreToolUse guard: deny Bash/Read calls that would print OpenClaw secrets.

Blocks reading the secret store, credential files, SSH private keys, and raw dumps of a
gateway's openclaw.json (inside an OpenClaw state dir or over ssh, not in source checkouts).
Listing (ls/stat/test) stays allowed. Everything else passes through.

Settings (environment, or ~/.config/openclaw-ops/config.env):
  OPENCLAW_OPS_GUARD=off   disable the guard
  GUARD_EXTRA_PATHS=a:b    more secret path fragments to protect, colon-separated
"""

import json
import os
import re
import sys
from pathlib import Path

READERS = r"\b(cat|less|more|head|tail|bat|nl|strings|xxd|od|hexdump|base64|jq|grep|egrep|rg|awk|sed|cut|sort|cp|scp|rsync|tee|pbcopy|vim?|nano|python3?|node)\b"
SECRET_PATTERNS = [
    r"\.openclaw/(secrets|credentials)\b",
    r"config-journal-fingerprint\.key",
]
SSH_KEY = re.compile(
    r"\.ssh/(?![^\s'\"]*\.pub\b)[^\s'\"|;&]*(id_[a-z0-9]+|ed25519|_rsa|\.pem)\b"
)
SSH_KEY_READ = re.compile(
    r"\b(cat|less|more|head|tail|bat|base64|xxd|od|strings|cp|scp|pbcopy)\s+[^|;&\n]*"
    + SSH_KEY.pattern
)
CONFIG_DUMP = re.compile(
    r"\b(cat|less|more|head|tail|bat|jq|nl)\b[^|;&\n]*openclaw\.json"
)
GATEWAY_CONTEXT = re.compile(r"\.openclaw\b|OPENCLAW_(STATE_DIR|HOME)\b|\bssh\s")
STATE_CONFIG = re.compile(r"/\.openclaw/openclaw\.json(\.(bak|pre-rollback)[^/]*)?$")
SECRET_GET = re.compile(r"\bopenclaw\s+secrets\s+store\s+get\b")

INSPECT_HINT = "Use the openclaw-ops helper instead: oc-remote.sh inspect.py summary | agent <id> (redacted)."


def load_settings() -> dict[str, str]:
    path = Path(
        os.environ.get(
            "OPENCLAW_OPS_CONFIG", Path.home() / ".config/openclaw-ops/config.env"
        )
    )
    settings: dict[str, str] = {}
    try:
        for line in path.read_text().splitlines():
            m = re.match(r"^(OPENCLAW_OPS_GUARD|GUARD_EXTRA_PATHS)=(.*)$", line.strip())
            if m:
                settings[m.group(1)] = m.group(2).strip("'\"")
    except OSError:
        pass
    for key in ("OPENCLAW_OPS_GUARD", "GUARD_EXTRA_PATHS"):
        if key in os.environ:
            settings[key] = os.environ[key]
    return settings


def secret_paths(settings: dict[str, str]) -> re.Pattern[str]:
    extra = [
        re.escape(p) for p in settings.get("GUARD_EXTRA_PATHS", "").split(":") if p
    ]
    return re.compile("|".join(SECRET_PATTERNS + extra))


def check_bash(cmd: str, secrets: re.Pattern[str]) -> str | None:
    if SECRET_GET.search(cmd):
        return "Reading secret-store values is blocked. Use secret-exists.sh to check a name exists."
    if secrets.search(cmd) and re.search(READERS, cmd):
        return "This command would read OpenClaw secret or credential files. Only list them (ls/stat), never print them."
    if SSH_KEY_READ.search(cmd):
        return "This command would print or copy an SSH private key."
    if CONFIG_DUMP.search(cmd) and GATEWAY_CONTEXT.search(cmd):
        return (
            "Dumping a gateway's openclaw.json raw can expose inline credentials. "
            + INSPECT_HINT
        )
    return None


def check_read(path: str, secrets: re.Pattern[str]) -> str | None:
    if secrets.search(path) or SSH_KEY.search(path):
        return "Reading this file would expose a secret or private key."
    home = os.environ.get("OPENCLAW_STATE_DIR") or os.environ.get("OPENCLAW_HOME")
    in_home = (
        bool(home)
        and os.path.basename(path).startswith("openclaw.json")
        and path.startswith(home.rstrip("/") + "/")
    )
    if STATE_CONFIG.search(path) or in_home:
        return (
            "Reading a gateway's openclaw.json raw can expose inline credentials. "
            + INSPECT_HINT
        )
    return None


def main() -> None:
    settings = load_settings()
    if settings.get("OPENCLAW_OPS_GUARD", "").lower() in ("off", "0", "false"):
        return
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    secrets = secret_paths(settings)
    tool = event.get("tool_name", "")
    args = event.get("tool_input") or {}
    if tool == "Bash":
        reason = check_bash(args.get("command", ""), secrets)
    elif tool == "Read":
        reason = check_read(args.get("file_path", ""), secrets)
    else:
        reason = None
    if reason:
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"openclaw-ops guard: {reason}",
                }
            },
            sys.stdout,
        )


if __name__ == "__main__":
    main()
