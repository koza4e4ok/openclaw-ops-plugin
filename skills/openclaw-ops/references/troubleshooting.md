# Troubleshooting

## Gateway killed by V8 heap OOM

Symptom: journal shows `FATAL ERROR ... heap out of memory`; agents stop answering or a reindex was interrupted.

- The heap cap is set with `--max-old-space-size` in the gateway unit. On a 2 GB VM it has to stay well below the installer's recommendation; raising it trades OOM for swapping. On a larger VM, first check that the cap is not left over from a smaller one (next section).
- On a small VM, reduce load first: `agents.defaults.maxConcurrent` 1, disable unused plugins (`plugins.entries.<id>.enabled: false`), keep zram swap on.
- Heavy weekly jobs that start several `openclaw` CLI subprocesses need long timeouts and should not overlap.

## Memory settings after a resize or a move

More RAM does not raise the limits by itself. OpenClaw keeps a stored `--max-old-space-size` through updates, `gateway install --force` and doctor repairs, so a cap chosen for a 2 GB VM stays in place on a 12 GB one.

1. `openclaw gateway status` prints a `Gateway heap` line with the current cap and the installer's recommendation (about half of the RAM, at most 8 GB on machines up to 32 GB).
2. The recommendation assumes the gateway has the machine to itself. Subtract what other jobs on the VM need at their peak, such as video rendering or local models, and leave room for memory outside the heap: the process uses more than its cap.
3. `agents.defaults.maxConcurrent` limits how many agent turns run at once. A value set for a small VM can go up in small steps, watching `MemAvailable` under real load. Unset, it defaults to 8 or 4 per CPU, whichever is higher, which is too many for a small VM.
4. `MIN_FREE_MB` in `config.env` is a safety floor for restarts. The default of 150 suits a 2 GB VM; about 500 is a sensible floor with 8 GB or more.

Raising a limit restarts the gateway, so show the user the old and new values first. How the cap is stored and overridden: https://docs.openclaw.ai/cli/gateway#manage-the-gateway-service

## Agent DB degraded ("database is locked", "session reclamation commit checkpoint expired")

A plain restart does not fix it.

1. `systemctl --user stop <unit>`
2. Back up `$OPENCLAW_STATE_DIR/agents/<id>/agent/` (all `openclaw-agent.sqlite*` files).
3. From the gateway user's home (not `/root`, or the gateway restore step fails with EACCES): `openclaw doctor --fix --non-interactive`
4. `systemctl --user start <unit>`

Read-only check per agent: `openclaw doctor --session-sqlite inspect --session-sqlite-agent <id>` (or `health.sh --deep`).

## SSH refuses to connect after a server change

`REMOTE HOST IDENTIFICATION HAS CHANGED` or `Host key verification failed`: the server's key is not the one SSH remembers. Expected after a move or a reinstall, a reason to stop otherwise. Follow "Connecting from your machine" in `moving-servers.md`; never turn host key checking off.

## Self-update fails with global-install-permission-denied

The npm global prefix is owned by root, so the gateway user cannot update itself. Updates go through a root job (`npm i -g openclaw@latest`, then restart the user service). Do not chown `/usr/lib/node_modules`.

## Turns time out right after a restart

`systemctl` reports the gateway active within seconds, but integrity checks and backfills keep a small VPS busy for about 10 minutes, and turns can time out meanwhile. Check `uptime`: wait for the load to drop before testing agents or concluding that a change broke something. "integrity check timed out" means a database was not verified, not that it is damaged.

## Agents answer with the wrong model, or not at all

`health.sh` lists which fallback models answered and counts provider errors:

- `status=429` with `spending cap`: the provider project's monthly cap is reached. Only the user can raise it.
- `status=402` / `credits are depleted`: prepaid credits are used up.
- `rate-limit retry wait`: a quota that resets hours or days later, such as a weekly subscription limit. Schedule heavy jobs after the reset, not just before it.

A fallback does not always take over. When a turn fails after the agent has already used tools, OpenClaw may not replay it on another model, because that could repeat its actions; the log then says `model fallback chain stopped`. A longer timeout only delays the same error. Ask the agent what it finished and let it continue, instead of sending the request again.

Fallbacks from the same provider account don't help when an account-wide limit is hit, so give each agent a fallback from another provider.

## A subscription limit runs out too fast

Agents that sign in with the same subscription share its limit, also with the user's own sessions on that account. Before changing anything, find out who spent it:

1. Compare usage per agent and per hour for the window in question, not for the whole day. Count cache reads and writes too: a long session sends its whole history again at every step.
2. Look for callers without a transcript. `openclaw infer model run` leaves no agent session behind, so scripts and timers that use it only show up in their own logs and in `systemctl --user list-timers`.
3. Look for retries. A script that asks again after `rate-limit retry wait` cannot succeed before the reset; it should stop, or go to another provider once.
4. Say what the logs do not explain. Use of the same account on other devices or on the web is not on the VM.

Usual fixes: a lower `contextTokens` for the model, so that sessions are compacted earlier, a cap on automatic review-and-fix rounds, and another provider for frequent checks.

## An agent on Antigravity cannot see pictures

Symptom: it says that a picture could not be viewed, or describes one that it never saw. Seen with OpenClaw 2026.12.16 and `agy` 1.6.4.

The `read` tool returns the picture, but Antigravity saves it to a file and usually passes the model only the path (`Resource offloaded to file://...`). Its own file viewer, which could open that file, is denied in contained sessions. Some pictures still get through, so one good answer proves nothing.

- Test with random codes: write a new code into each picture, ask for all of them in order with `null` for any the model cannot see, and compare. Run the same test on a model that is known to see pictures, to be sure that the test works.
- For a script that only needs an answer about pictures, call `agy` directly, from an empty temporary folder that holds just the pictures:

  ```bash
  agy --no-server --mode plan --sandbox --model <model> --effort medium --output-format json -p "<question with the file paths>" < /dev/null
  ```

  This runs outside OpenClaw's containment, so keep plan mode and the sandbox, never add `--dangerously-skip-permissions`, and pass only the environment variables it needs.
- Keep the codes in production: accept an answer only if every code is right, and otherwise ask a model from another provider.
- Do not edit the generated deny rule (`acpx/agy-contained/deny.mjs`). It is a safety barrier, and OpenClaw writes it again.

## Other limits of agents on Antigravity

- Antigravity models (`acp-antigravity/...`) only work for full chat replies. OpenClaw rejects them for one-off calls, so `utilityModel` needs another provider.
- Memory search may not be offered as a direct tool. If the agent says that it is unavailable, add the `tool_search` route to its `AGENTS.md`.
- A session with full access runs as the gateway user without asking, so it can read whatever that user can, secrets included. Do not use it for agents that read untrusted content such as email, and repeat the tool-less test (see "Tool policy gotchas") before moving a restricted agent to it.

## Memory search stops after its model changes

A new embedding model cannot read the old index, so memory search pauses until every note is indexed again. `openclaw memory index --force --agent <id>` needs the gateway stopped, which takes all agents offline.

Measure the time per chunk first. A local model on a VPS without a GPU took 1.1 to 1.7 seconds per chunk, or almost two hours for 4,500 chunks. Index one agent at a time, start the gateway in between, and do it when nobody needs the agents. Pause timers that depend on the gateway.

## The nightly backup is too large or incomplete

- Too large: look for toolchains, caches and cloned repos under `tmp/` in the agent's workspace and add them to its `.gitignore`. A clone inside a workspace is saved only as a pointer, so its unpushed work is not in the backup.
- Incomplete: workspaces are not the whole setup. Check that root's scripts, system units and other services on the VM are backed up too, without their secrets.

## "no such column" after an update

The database schema is behind the installed version. Check whether the message comes from `state/openclaw.sqlite` or an agent DB, stop the gateway, back up that database, then run `openclaw doctor --fix --non-interactive`. The doctor can take 20 minutes or more and copies every agent DB, so check free disk space first.

## Tool policy gotchas

- To make an agent tool-less, set `tools.deny: ["*"]` **and** turn Code Mode off (`tools.codeMode.enabled: false`). Do not use `tools.allow: []`: OpenClaw 2026.12.16 treated the empty list as not set, and the agent could run commands and read files. Test it afterwards: ask the agent to create a harmless file and to read another one. Lookup tools such as `tool_search` may stay visible, so check that they lead nowhere too.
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

`oc-remote.sh rollback.sh $OPENCLAW_STATE_DIR/openclaw.json.bak-<timestamp>` shows which settings would change. Add `--yes` before the path to restore the backup and restart the gateway. It keeps the replaced config as `openclaw.json.pre-rollback-<timestamp>`, which `rollback.sh` also accepts, so a rollback can be undone.
