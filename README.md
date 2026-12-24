# openclaw-ops

**Unofficial** Claude Code plugin for running a self-hosted [OpenClaw](https://openclaw.ai) gateway on a Linux VPS over SSH. Not affiliated with or endorsed by the OpenClaw project.

It gives Claude the safety rules for working on a live gateway, a read-only health report, and a guided flow for adding a new Telegram bot agent with a staged, validated and backed-up config change.

It is distributed from this GitHub repository, not through Claude's plugin directory (the directory only accepts scripts from Verified organizations). Install it with the commands under [Setup](#setup).

## Requirements

- An OpenClaw gateway (tested with 2026.10.x to 2026.12.16) running as a **systemd user service** of a dedicated Unix user (default `openclaw`, unit `openclaw-gateway`).
- **Telegram multi-account** setup: one bot per agent in `channels.telegram.accounts`, a forum group with one topic per agent, bot tokens in the OpenClaw secret store. Other channels are not supported by `/new-bot`.
- SSH access as `root` (or a user with passwordless `sudo -u <gateway user>`), set up as a `Host` entry in your `~/.ssh/config`. The plugin only uses that alias; it never reads key files or other credentials itself.
- Python 3.10+ on the VM and on your machine.

Run `preflight.sh` (below) to check a VM against these assumptions before changing anything.

## What's inside

| Part                        | What it does                                                                                                                                                                                                |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `openclaw-ops` skill        | Loads for OpenClaw VM work: connection, rules, config layout, troubleshooting and server-move references                                                                                                          |
| `/new-bot <id> [role]`      | Preflight → spec → BotFather steps → you store the token → staged and validated config → workspace from templates → apply with backup → smoke test → team docs. Stops for your approval before every change |
| `/openclaw-health [--deep]` | Gateway state and memory, crash and provider-error counts, agents running on a fallback model, failed units, timers, last backup, agent DBs. Changes nothing                                                                                     |
| Optional secret guard       | `scripts/guard.py`: a hook you can enable yourself that blocks Bash/Read calls that would print the secret store, credential files, SSH private keys or a gateway's raw `openclaw.json` (see below)        |
| `stage-model.py`            | Stages and validates a model or fallback change for existing agents, and can test each model first                                                                                                          |
| `scripts/oc-remote.sh`      | Runs one plugin script on the VM. Script, arguments and attachments travel over stdin, never interpolated into the ssh command line                                                                         |

## Setup

1. Install:

   ```bash
   claude plugin marketplace add koza4e4ok/openclaw-ops-plugin
   claude plugin install openclaw-ops@openclaw-ops
   ```

2. Add your VM to `~/.ssh/config`, for example:

   ```
   Host openclaw-vm
     HostName 203.0.113.10
     User root
     IdentitiesOnly yes
   ```

   Add the login settings you normally use for that server (an `IdentityFile` line, an SSH agent or a hardware key). Check that `ssh openclaw-vm true` works without a prompt.

3. Copy `config.example.env` to `~/.config/openclaw-ops/config.env` and fill it in, with `OPENCLAW_HOST` set to that alias. Shell variables with the same names override the file. `OPENCLAW_STATE_DIR` is the gateway's state directory (before 0.4.2 it was called `OPENCLAW_HOME`; an old `OPENCLAW_HOME` line in the file is still read as the state dir, but rename it, since the `openclaw` CLI gives that name a different meaning).
4. Check the VM:

   ```bash
   ~/.claude/plugins/cache/openclaw-ops/openclaw-ops/<version>/scripts/oc-remote.sh preflight.sh
   ```

   or ask Claude to "run the openclaw preflight".

5. Optional, recommended: enable the [secret guard](#optional-secret-guard).

## Optional secret guard

`scripts/guard.py` is a `PreToolUse` hook that stops Claude from running commands that would print secrets. It runs before every Bash and Read call in every project, so the plugin doesn't install it; you turn it on yourself:

1. Copy it to a stable path (the plugin's own folder changes with each version):

   ```bash
   mkdir -p ~/.claude/hooks && cp ~/.claude/plugins/cache/openclaw-ops/openclaw-ops/<version>/scripts/guard.py ~/.claude/hooks/openclaw-ops-guard.py
   ```

2. Add this to `~/.claude/settings.json` (merge it into an existing `hooks` block if you have one):

   ```json
   {
     "hooks": {
       "PreToolUse": [
         {
           "matcher": "Bash|Read",
           "hooks": [{ "type": "command", "command": "python3 \"$HOME/.claude/hooks/openclaw-ops-guard.py\"", "timeout": 10 }]
         }
       ]
     }
   }
   ```

3. Restart Claude Code. You can also ask Claude to "enable the openclaw-ops guard"; it shows you the change before making it.

The guard reads `GUARD_EXTRA_PATHS` and `OPENCLAW_OPS_GUARD` from `~/.config/openclaw-ops/config.env`. After updating the plugin, copy `guard.py` again to pick up changes.

## Security model

- **Secrets never pass through Claude.** `/new-bot` prints a command you run in your own terminal; `openclaw secrets store set` prompts with masked input. Claude only checks that the name exists (`secret-exists.sh`).
- **What runs as root:** `oc-remote.sh` connects to the `$OPENCLAW_HOST` alias from your `~/.ssh/config` (typically as root) and drops to the gateway user with `sudo -u` for everything except `health.sh`, which reads system timers and the journal. No script writes outside `$OPENCLAW_STATE_DIR` and `/tmp/oc-ops.*` (removed after each run).
- **Config changes:** staged copy → `openclaw config validate` → backup `openclaw.json.bak-<timestamp>` → swap → restart → wait until ready. Refuses if the live config changed since staging, and when RAM is below `MIN_FREE_MB` unless `FORCE_LOW_MEM=1`.
- **Rollback:** `oc-remote.sh rollback.sh <backup>` shows which settings would change; with `--yes` it validates and restores the backup, keeps a `pre-rollback` copy that can be restored the same way, and restarts the gateway.
- **Secret guard (opt-in):** once you enable it, runs before every Bash and Read call. It only matches OpenClaw secret paths, SSH private keys and `openclaw.json` inside an OpenClaw state dir or over ssh, so OpenClaw source checkouts are not affected. Add your own secret paths with `GUARD_EXTRA_PATHS`, or turn it off with `OPENCLAW_OPS_GUARD=off`. It is a safety net, not a sandbox.
- **Logs:** health reports count crash signatures instead of printing journal lines, because the gateway journal can contain agents' replies.

## Privacy

This plugin collects no data and sends nothing to its author or any third party.

- It runs on your machine inside Claude Code and connects only to the server you configure (`OPENCLAW_HOST`), over SSH, using the login settings in your own `~/.ssh/config`. The plugin never reads key files, tokens or passwords. Your settings stay in `~/.config/openclaw-ops/config.env`.
- On that server it reads the OpenClaw config, systemd state and logs to answer your requests, and writes only under `$OPENCLAW_STATE_DIR` and a temporary `/tmp/oc-ops.*` folder that is deleted after each run.
- What it reads is shown to Claude in your session, the same as any command Claude runs for you. Secret values are redacted, and the optional secret guard blocks commands that would print them.
- It has no telemetry, analytics or network calls of its own.

## Development

```bash
python3 -m unittest discover -s tests
ruff check . && ruff format --check .
claude plugin validate .
```

After editing a local install, bump `version` in `.claude-plugin/plugin.json` and run `claude plugin update openclaw-ops@openclaw-ops`.

## License

MIT
