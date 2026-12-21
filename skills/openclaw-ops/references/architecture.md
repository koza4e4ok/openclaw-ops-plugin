# OpenClaw VM architecture

Paths below use `$OPENCLAW_STATE_DIR` (default `/home/openclaw/.openclaw`).

## Processes

- Gateway: systemd **user** service `$OPENCLAW_GATEWAY_UNIT` (default `openclaw-gateway`) of `$OPENCLAW_USER`. Manage it as that user with `XDG_RUNTIME_DIR=/run/user/<uid>` set (`oc-remote.sh` does this): `systemctl --user restart <unit>`.
- `gateway.reload.mode` defaults to `hybrid`: many edits hot-reload, but new channel accounts and agents need a restart to be safe.
- Logs: `journalctl _SYSTEMD_USER_UNIT=<unit>.service`. The journal contains agents' final replies, so filter for errors and never paste whole logs.

## openclaw.json

- `agents.defaults`: default workspace, model, `systemAgent.agentId` (the first-contact agent), `maxConcurrent`, heartbeat.
- `agents.entries.<id>`: one agent, with `name`, `workspace`, `agentDir`, `identity` (name, theme, emoji, avatar), `model` (primary and fallbacks), `tools` (`profile`, `alsoAllow`, `agentToAgent.send`, and `exec.mode` for shell-tool approval), `groupChat.mentionPatterns`, `subagents.allowAgents`, and optionally `thinkingDefault` and `tts.persona`.
- `channels.telegram.accounts.<id>`: one bot, with `groups.<group_id>.requireMention`, `topics.<topic_id>.requireMention`, and `botToken`, which points at a secret-store entry named `<BOT_STORE_PREFIX><ID>` (default prefix `TELEGRAM_BOT_TOKEN_`) instead of holding the token. The system agent uses account `default`.
- `channels.telegram`: `dmPolicy` and `groupPolicy` allowlists (`allowFrom`, `groupAllowFrom`), so only the owner triggers agents.
- `bindings[]`: routing entries `{type: route, agentId, match: {channel: telegram, accountId}}`. The system agent also has a catch-all binding for every account.

A bot "owns" a topic when its account sets `requireMention: false` for that topic; elsewhere in the group it answers only when mentioned or replied to.

Model refs are `provider/model`, optionally `@provider:profile`. A model pinned at job level to a provider whose auth profile is missing fails ("anthropic:default not configured for google").

## Workspaces

- `agents.defaults.workspace` (usually `$OPENCLAW_STATE_DIR/workspace`, the system agent's); new agents get `workspace-<id>` next to it. Each entry's `workspace` key is authoritative. Each is its own git repo.
- Files: `SOUL.md` (persona, mission, "How to reply", boundaries), `IDENTITY.md`, `AGENTS.md` (role, handoffs, then shared conventions from "## First Run" on), `USER.md` (owner directives), `avatars/`, `memory/`.
- Agent state: `$OPENCLAW_STATE_DIR/agents/<id>/agent/openclaw-agent.sqlite` (sessions, memory index) and `agents/<id>/sessions`.
- Shared docs for all agents: `$OPENCLAW_STATE_DIR/shared-knowledge/` (`team.md`, `conventions.md`, `handoffs.md`, `decisions/` ADRs, `projects/`, `runbooks/`).

## Secret store

- `openclaw secrets store list` (values masked), `set <NAME>` (masked prompt; run by the user), `rm <NAME>`. `get` refuses secret kinds.
- Names ending in `_TOKEN`, `_API_KEY`, `_SECRET`, `_PASSWORD` are stored as kind `secret`.
- After changing a secret, `openclaw secrets reload` or restart the gateway.

## Ops

- `$OPENCLAW_STATE_DIR/ops/`: scripts behind user timers (`openclaw-backup`, `-health`, `-cost`, `-eval`, `-pr-review`, `-issue-to-pr`, `-sentry`). List with `systemctl --user list-timers`.
- Root timers may exist for OS-level jobs (for example a weekly update). List with `systemctl list-timers`.
- Config backups: `openclaw.json.bak-<timestamp>` next to the live file, and `openclaw.json.pre-rollback-<timestamp>` for configs a rollback replaced. Staged configs are in `$OPENCLAW_STATE_DIR/staging/`; the `.base` file next to each holds the hash of the live config it was staged from.
