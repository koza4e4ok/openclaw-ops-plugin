---
name: openclaw-ops
description: Use for any work on the self-hosted OpenClaw gateway VM - its agents and Telegram bots, openclaw.json, the secret store, systemd timers and ops scripts, shared-knowledge docs, gateway crashes, memory pressure, updates, or a move to a new server. Covers the safety rules and the helper that runs scripts on the VM.
---

# Operating the OpenClaw VM

The gateway runs on a VPS, often a small one, as a systemd user service owned by `$OPENCLAW_USER`. Other agents and sessions edit the same VM, so always read live state before changing anything.

## Connection

Settings come from `~/.config/openclaw-ops/config.env` (template: `${CLAUDE_PLUGIN_ROOT}/config.example.env`); variables already exported in the shell win. If neither has `OPENCLAW_HOST`, ask the user for the values and offer to write the file. `OPENCLAW_HOST` is a `Host` alias from the user's `~/.ssh/config`, which holds the address, user and login settings; the plugin never reads or handles key files itself. If the alias doesn't exist yet, show the user the README's example entry and let them add their own login settings. If SSH reports a changed host key, stop and follow `references/moving-servers.md`; never bypass the check.

Run anything on the VM through the helper, never by building an ssh command line with interpolated values:

```bash
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh preflight.sh                       # does this VM match the plugin's assumptions?
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh inspect.py summary                 # agents, models, topics, RAM
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh inspect.py agent <id>              # one agent, redacted
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh --as-root health.sh [--deep]       # health report
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh stage-model.py [--test] <id>=<model>  # stage a model change (see below)
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh [--as-root] [--attach NAME=PATH] <script.py|.sh> [args]
```

The helper sends the script, arguments and attachments over stdin, runs it as the gateway user (or root with `--as-root`) from that user's home, and deletes the temp dir afterwards. For a one-off check, write a short script to the scratchpad and run it the same way.

## Rules

1. **Never print secret values.** Bot tokens, API keys and OAuth tokens live in the OpenClaw secret store (`openclaw secrets store ...`) and under `$OPENCLAW_STATE_DIR/secrets` / `credentials`. Do not `cat`, `grep`, `jq` or `get` them, and do not dump `openclaw.json` raw; use `inspect.py`, which redacts. The optional secret guard (`scripts/guard.py`) blocks the common cases once enabled. If a secret is printed anyway, say so and recommend rotating it.
2. **The user enters secrets, not Claude.** For a new token, give the user the command from `oc-remote.sh --print-secret-cmd <NAME>` to run in their own terminal. It prompts with masked input.
3. **Stage, validate, back up, then apply.** Never edit the live `openclaw.json` in place. Write a staged copy, run `OPENCLAW_CONFIG_PATH=<staged> openclaw config validate`, back up the live file, swap it in, restart, and check. `stage-agent.py` (new agents) and `stage-model.py` (model changes) stage and validate; `apply-config.sh` does the rest and refuses with exit 4 if the live config changed since staging: stage again, never bypass it without comparing the files. For other changes, follow the same pattern by hand: write the live file's `sha256sum` to `<staged>.base` when you copy it. Do not pipe `openclaw config validate` into `tail` under `set -e`; capture to a file first.
4. **Watch RAM.** Small VPSes have little memory. Every `openclaw` CLI call starts Node (hundreds of MB). Check `MemAvailable` before restarts or heavy commands; `apply-config.sh` refuses below `MIN_FREE_MB`. `openclaw agent --local` is refused while the gateway runs.
5. **Show the change and get a yes before applying** anything that restarts the gateway, changes an agent, or posts to Telegram. Check for running agent turns and jobs again right before a restart, not only when you plan it: a restart kills them, and they do not resume.
6. **Run `preflight.sh` before the first change in a session.** If it FAILs, stop and tell the user what does not match instead of adapting the scripts on the fly.
7. **Never pass newline-separated lists into a remote command line** from zsh. Put them in a file and attach it.

## Changing models

```bash
R=${CLAUDE_PLUGIN_ROOT}/scripts
$R/oc-remote.sh stage-model.py --test main=anthropic/claude-sonnet-5-6 maya_dev=,google/gemini-helium
$R/oc-remote.sh apply-config.sh <staged-path>
```

`AGENT=PRIMARY[,FALLBACK...]`: leave the primary empty to change only the fallbacks, or name only a primary to keep them. `--thinking AGENT=LEVEL` sets the thinking level. `--test` sends one short billed prompt per model through the running gateway; exit 3 means the config is valid but a model did not answer, so tell the user before applying.

If the installed OpenClaw doesn't list a model yet, add an entry with `--attach models.json=<file>` (`{"<provider>": [{"id": ..., "name": ..., "contextWindow": ..., "maxTokens": ..., "cost": {...}}]}`), with values from the provider's docs. Without a listed entry OpenClaw may also pick a different default thinking level, so set `--thinking` if cost matters.

After a restart, test the agents only once the load average drops; startup checks take about 10 minutes on a small VPS and turns can time out until then.

## Optional secret guard

`${CLAUDE_PLUGIN_ROOT}/scripts/guard.py` is a `PreToolUse` hook for Bash and Read that the user enables in their own settings; the plugin doesn't install it. If the user asks to enable it, or before the first VM change in a session when `~/.claude/hooks/openclaw-ops-guard.py` doesn't exist:

1. Offer to enable it and show the exact change first.
2. On a yes: copy `guard.py` to `~/.claude/hooks/openclaw-ops-guard.py`, and add a `PreToolUse` entry with matcher `Bash|Read` and command `python3 "$HOME/.claude/hooks/openclaw-ops-guard.py"` (timeout 10) to `~/.claude/settings.json`, merging with any existing hooks.
3. Tell the user to restart Claude Code for it to take effect.

## References

- `references/architecture.md`: config layout (agents, Telegram accounts, bindings), workspaces, secret store, ops timers.
- `references/moving-servers.md`: moving the gateway to a new server, the changed SSH host key, and checks afterwards.
- `references/troubleshooting.md`: gateway OOM, memory settings after a resize, locked agent DBs, failed self-update, subscription limits that run out too fast, pictures and other limits on Antigravity, re-indexing memory, backups, tool-policy gotchas.
- To add a bot, use the `/new-bot` skill. For a health report, use `/openclaw-health`.
