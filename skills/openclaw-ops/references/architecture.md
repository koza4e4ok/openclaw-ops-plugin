# OpenClaw VM architecture

Paths below use `$OPENCLAW_HOME` (default `/home/openclaw/.openclaw`).

## Processes

- Gateway: systemd **user** service `$OPENCLAW_GATEWAY_UNIT` (default `openclaw-gateway`) of `$OPENCLAW_USER`. Manage it as that user with `XDG_RUNTIME_DIR=/run/user/<uid>` set (`oc-remote.sh` does this): `systemctl --user restart <unit>`.
- `gateway.reload.mode` defaults to `hybrid`: many edits hot-reload, but new channel accounts and agents need a restart to be safe.
- Logs: `journalctl _SYSTEMD_USER_UNIT=<unit>.service`. The journal contains agents' final replies, so filter for errors and never paste whole logs.

## openclaw.json

| Key                               | What it holds                                                                                                                                                                                                                                                                   |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `agents.defaults`                 | default workspace, model, `systemAgent.agentId` (the first-contact agent), `maxConcurrent`, heartbeat                                                                                                                                                                           |
| `agents.entries.<id>`             | one agent: `name`, `workspace`, `agentDir`, `identity` (name/theme/emoji/avatar), `model` (primary + fallbacks), `tools` (`profile`, `alsoAllow`, `agentToAgent.send`, `exec`), `groupChat.mentionPatterns`, `subagents.allowAgents`, optional `thinkingDefault`, `tts.persona` |
| `channels.telegram.accounts.<id>` | one bot: `groups.<group_id>.requireMention` and `topics.<topic_id>.requireMention`, `botToken` as a secret-store ref `{source: store, provider: default, id: <SECRET_NAME_PREFIX><ID>}` (default prefix `TELEGRAM_BOT_TOKEN_`). The system agent uses account `default`.                                                |
| `channels.telegram`               | `dmPolicy` / `groupPolicy` allowlists (`allowFrom`, `groupAllowFrom`): only the owner triggers agents                                                                                                                                                                           |
| `bindings[]`                      | routing: `{type: route, agentId, match: {channel: telegram, accountId}}`; the system agent also has an `accountId: "*"` catch-all                                                                                                                                               |

A bot "owns" a topic when its account sets `requireMention: false` for that topic; elsewhere in the group it answers only when mentioned or replied to.

Model refs are `provider/model`, optionally `@provider:profile`. A model pinned at job level to a provider whose auth profile is missing fails ("anthropic:default not configured for google").

## Workspaces

- `agents.defaults.workspace` (usually `$OPENCLAW_HOME/workspace`, the system agent's); new agents get `workspace-<id>` next to it. Each entry's `workspace` key is authoritative. Each is its own git repo.
- Files: `SOUL.md` (persona, mission, "How to reply", boundaries), `IDENTITY.md`, `AGENTS.md` (role, handoffs, then shared conventions from "## First Run" on), `USER.md` (owner directives), `avatars/`, `memory/`.
- Agent state: `$OPENCLAW_HOME/agents/<id>/agent/openclaw-agent.sqlite` (sessions, memory index) and `agents/<id>/sessions`.
- Shared docs for all agents: `$OPENCLAW_HOME/shared-knowledge/` (`team.md`, `conventions.md`, `handoffs.md`, `decisions/` ADRs, `projects/`, `runbooks/`).

## Secret store

- `openclaw secrets store list` (values masked), `set <NAME>` (masked prompt; run by the user), `rm <NAME>`. `get` refuses secret kinds.
- Names ending in `_TOKEN`, `_API_KEY`, `_SECRET`, `_PASSWORD` are stored as kind `secret`.
- After changing a secret, `openclaw secrets reload` or restart the gateway.

## Ops

- `$OPENCLAW_HOME/ops/`: scripts behind user timers (`openclaw-backup`, `-health`, `-cost`, `-eval`, `-pr-review`, `-issue-to-pr`, `-sentry`). List with `systemctl --user list-timers`.
- Root timers may exist for OS-level jobs (for example a weekly update). List with `systemctl list-timers`.
- Config backups: `openclaw.json.bak-<timestamp>` next to the live file; staged configs in `$OPENCLAW_HOME/staging/`.
