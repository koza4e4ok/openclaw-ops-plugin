# Troubleshooting

## Gateway killed by V8 heap OOM

Symptom: journal shows `FATAL ERROR ... heap out of memory`; agents stop answering or a reindex was interrupted.

- The heap cap is set with `--max-old-space-size` in the gateway unit. On a 2 GB VM it has to stay well below the installer's recommendation; raising it trades OOM for swapping.
- Reduce load first: `agents.defaults.maxConcurrent` 1, disable unused plugins (`plugins.entries.<id>.enabled: false`), keep zram swap on.
- Heavy weekly jobs that start several `openclaw` CLI subprocesses need long timeouts and should not overlap.

## Agent DB degraded ("database is locked", "session reclamation commit checkpoint expired")

A plain restart does not fix it.

1. `systemctl --user stop <unit>`
2. Back up `$OPENCLAW_STATE_DIR/agents/<id>/agent/` (all `openclaw-agent.sqlite*` files).
3. From the gateway user's home (not `/root`, or the gateway restore step fails with EACCES): `openclaw doctor --fix --non-interactive`
4. `systemctl --user start <unit>`

Read-only check per agent: `openclaw doctor --session-sqlite inspect --session-sqlite-agent <id>` (or `health.sh --deep`).

## Self-update fails with global-install-permission-denied

The npm global prefix is owned by root, so the gateway user cannot update itself. Updates go through a root job (`npm i -g openclaw@latest`, then restart the user service). Do not chown `/usr/lib/node_modules`.

## Tool policy gotchas

- To make an agent tool-less, set `tools.allow: []` **and** turn Code Mode off; a profile or deny list alone still leaves Code Mode exec.
- `openclaw agent exec` ignores per-agent tool policy.
- There is no agent-level `toolSearch` key; `config validate` rejects it.
- Session archives are indexed for memory search; disable `memory.search` for agents whose sessions must not be embedded.

## Bot does not answer in its topic

1. `inspect.py agent <id>`: is the topic under the account's group with `requireMention: false`, and is there a `bindings` route for the account?
2. The bot's token is in the secret store: `oc-remote.sh secret-exists.sh <NAME>` (prints only the name).
3. In BotFather, the bot must be a member of the group. With privacy mode on it still sees mentions and replies; to read every message in its own topic, turn privacy mode off (`/setprivacy` → Disable) and re-add the bot to the group, or make it a group admin.
4. The sender must be in `groupAllowFrom`.
5. Journal: filter for the account id and `error|warn`.

## Rolling back a config change

`oc-remote.sh rollback.sh $OPENCLAW_STATE_DIR/openclaw.json.bak-<timestamp>` restores the backup (keeping a `pre-rollback` copy) and restarts the gateway.
