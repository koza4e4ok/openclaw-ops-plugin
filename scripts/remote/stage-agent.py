"""Stage a new Telegram bot agent into a copy of openclaw.json and validate it.

Reads the agent spec from $OC_TMP/spec.json (see skills/new-bot/SKILL.md for the fields),
writes $OPENCLAW_STATE_DIR/staging/openclaw.<id>.<timestamp>.json (and its .base hash) and runs
`openclaw config validate` against it. The live config is never touched.
"""

import copy
import json
import os
import re
import sys
from typing import Any

from staging import HOME, fail, load_live, require_mem, stage

GROUP = os.environ.get("TELEGRAM_GROUP_ID", "")


def str_field(
    spec: dict, key: str, pattern: str | None = None, default: str | None = None
) -> str:
    v = spec.get(key, default)
    if not isinstance(v, str) or not v.strip():
        fail(f"spec.{key} is required")
    if pattern and not re.fullmatch(pattern, v):
        fail(f"spec.{key}={v!r} must match {pattern}")
    return v


def list_field(spec: dict, key: str, default: list) -> list[str]:
    v = spec.get(key, default)
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        fail(f"spec.{key} must be a list of strings")
    return v


def mention_pattern(word: str) -> str:
    first = word[0]
    head = f"[{first.upper()}{first.lower()}]" if first.isalpha() else re.escape(first)
    return f"[@＠]{head}{re.escape(word[1:])}\\b"


def build(
    spec: dict, entries: dict, workspace_base: str = HOME
) -> tuple[str, dict, dict, dict, list[str]]:
    aid = str_field(spec, "id", r"[a-z][a-z0-9_]{1,31}")
    name = str_field(spec, "name")
    theme = str_field(spec, "theme")
    emoji = str_field(spec, "emoji")
    topic = str_field(spec, "topicId", r"\d{1,6}")
    bot = str_field(spec, "botUsername", r"[A-Za-z][A-Za-z0-9_]{3,30}[Bb][Oo][Tt]")
    secret = str_field(
        spec,
        "secretName",
        r"[A-Z][A-Z0-9_]{0,127}",
        f"{os.environ.get('BOT_STORE_PREFIX', 'TELEGRAM_BOT_TOKEN_')}{aid.upper()}",
    )
    model = spec.get("model") or {}
    if not isinstance(model.get("primary"), str):
        fail("spec.model.primary is required")
    send_to = list_field(spec, "sendTo", ["main"])
    add_back = list_field(spec, "addBackFrom", [])
    for other in send_to + add_back:
        if other not in entries:
            fail(f"unknown agent {other!r} in sendTo/addBackFrom")
    if not GROUP:
        fail("TELEGRAM_GROUP_ID is not set")

    identity = {"name": name, "theme": theme, "emoji": emoji}
    if spec.get("avatar"):
        identity["avatar"] = str_field(spec, "avatar", r"avatars/[A-Za-z0-9_.-]+")
    entry: dict[str, Any] = {
        "name": aid,
        "workspace": os.path.join(workspace_base, f"workspace-{aid}"),
        "agentDir": os.path.join(HOME, "agents", aid, "agent"),
        "identity": identity,
        "tools": {
            "profile": spec.get("toolProfile", "coding"),
            "agentToAgent": {"send": send_to},
            "alsoAllow": list_field(spec, "alsoAllow", ["message"]),
        },
        "model": {
            "primary": model["primary"],
            "fallbacks": list_field(model, "fallbacks", []),
        },
        "groupChat": {
            "mentionPatterns": [
                mention_pattern(w)
                for w in list_field(spec, "mentionNames", [name.split()[0]])
            ]
            + [f"[@＠]{re.escape(bot)}\\b"]
        },
        "subagents": {"allowAgents": []},
    }
    if spec.get("thinkingDefault"):
        entry["thinkingDefault"] = str_field(
            spec, "thinkingDefault", r"off|minimal|low|medium|high|xhigh"
        )
    if spec.get("ttsPersona"):
        entry["tts"] = {"persona": str_field(spec, "ttsPersona", r"[a-z0-9_-]+")}

    account = {
        "enabled": True,
        "groups": {
            GROUP: {
                "requireMention": True,
                "topics": {topic: {"requireMention": False}},
            }
        },
        "botToken": {"source": "store", "provider": "default", "id": secret},
    }
    binding = {
        "type": "route",
        "agentId": aid,
        "match": {"channel": "telegram", "accountId": aid},
    }
    return aid, entry, account, binding, add_back


def workspace_base(config: dict) -> str:
    default_ws = config.get("agents", {}).get("defaults", {}).get("workspace")
    return os.path.dirname(default_ws.rstrip("/")) if default_ws else HOME


def main() -> None:
    with open(os.path.join(os.environ["OC_TMP"], "spec.json")) as f:
        spec = json.load(f)
    live, base_sha = load_live()
    staged = copy.deepcopy(live)
    entries = staged.setdefault("agents", {}).setdefault("entries", {})
    accounts = (
        staged.setdefault("channels", {})
        .setdefault("telegram", {})
        .setdefault("accounts", {})
    )

    aid, entry, account, binding, add_back = build(
        spec, entries, workspace_base(staged)
    )
    if aid in entries or aid in accounts:
        fail(f"{aid} already exists in the live config")

    entries[aid] = entry
    accounts[aid] = account
    staged.setdefault("bindings", []).append(binding)
    for other in add_back:
        send = (
            entries[other]
            .setdefault("tools", {})
            .setdefault("agentToAgent", {})
            .setdefault("send", [])
        )
        if aid not in send:
            send.append(aid)

    print("== additions")
    print(
        json.dumps(
            {
                f"agents.entries.{aid}": entry,
                f"channels.telegram.accounts.{aid}": account,
                "bindings[+]": binding,
                "agentToAgent.send += " + aid: add_back,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    require_mem()
    sys.exit(0 if stage(staged, base_sha, aid) else 1)


if __name__ == "__main__":
    main()
