---
name: new-bot
description: Add a new Telegram bot agent to the OpenClaw gateway - spec, BotFather, secret, staged config, workspace, restart, smoke test, team docs.
argument-hint: <agent_id> [short description of the role]
disable-model-invocation: true
---

# Add a new bot agent

Load the `openclaw-ops` skill first and follow its rules. `R=${CLAUDE_PLUGIN_ROOT}/scripts`. Keep a task list with one item per step below. Stop at every **Gate** until the user answers.

## 1. Check the VM and look at the live team

```bash
$R/oc-remote.sh preflight.sh
$R/oc-remote.sh inspect.py summary
$R/oc-remote.sh inspect.py check-id <agent_id>
```

If preflight FAILs, stop and explain what does not match (wrong `OPENCLAW_GATEWAY_UNIT`, `TELEGRAM_GROUP_ID` or `TEMPLATE_AGENT`, or a non-Telegram setup); do not work around it.

Read `shared-knowledge/team.md` for roles and topic owners (`oc-remote.sh` with a one-line `cat` script is fine; it holds no secrets). If the id is taken, ask for another. If `MemAvailable` is under `MIN_FREE_MB`, tell the user that another agent adds load and ask whether to continue.

## 2. Write the spec

Draft `spec.json` in the scratchpad from `$ARGUMENTS` and the team context, filling sensible defaults, then show it to the user. Fields:

| Field                                                                       | Required | Notes                                                       |
| --------------------------------------------------------------------------- | -------- | ----------------------------------------------------------- |
| `id`                                                                        | yes      | `^[a-z][a-z0-9_]{1,31}$`, e.g. `shinji_ops`                 |
| `name`, `emoji`, `theme`                                                    | yes      | display identity; `theme` is the one-line role              |
| `botUsername`                                                               | yes      | the BotFather username, must end in `bot`                   |
| `topicId`, `topicName`                                                      | yes      | forum topic the bot owns (created in step 3)                |
| `model.primary`, `model.fallbacks`                                          | yes      | copy the provider mix of similar agents                     |
| `toolProfile`                                                               | no       | default `coding`                                            |
| `alsoAllow`                                                                 | no       | default `["message"]`                                       |
| `sendTo`                                                                    | no       | agents it may message, default `["main"]`                   |
| `addBackFrom`                                                               | no       | agents that get this one added to their `agentToAgent.send` |
| `mentionNames`                                                              | no       | default first word of `name`                                |
| `thinkingDefault`, `ttsPersona`, `avatar`                                   | no       | `avatar` is `avatars/<file>`                                |
| `roleTitle`, `persona`, `vibe`, `mission`, `standardResponse`, `boundaries` | yes      | prose for SOUL/IDENTITY                                     |
| `personality`, `roleBullets`                                                | yes      | lists of bullet strings                                     |
| `secretName`                                                                | no       | default `$BOT_STORE_PREFIX<ID>`                           |

Match the voice of the existing SOUL.md files: short, concrete, owner-facing. Boundaries must say what the agent never does (merge, publish, approve, post outside its account).

**Gate:** the user approves the spec.

## 3. Manual steps for the user

Claude never sees the token. Give the user these steps, with the secret command from `$R/oc-remote.sh --print-secret-cmd <SECRET_NAME>`:

1. In @BotFather: `/newbot`, set the name and the `botUsername` from the spec. Optionally `/setuserpic`, `/setdescription`.
2. If the bot should read every message in its own topic: `/setprivacy` → Disable (or make it a group admin later).
3. Add the bot to the team group. Create the forum topic and send the topic link or ID (the number after the group in a message link) so `topicId` in the spec is right.
4. In their own terminal, run the printed command and paste the token at the masked prompt.

**Gate:** the user confirms all four are done. Then check that the secret exists without reading it: `$R/oc-remote.sh secret-exists.sh <SECRET_NAME>`.

## 4. Stage and validate

```bash
$R/oc-remote.sh --attach spec.json=<scratchpad>/spec.json stage-agent.py
```

It prints the added config blocks, the validator output and the staged path. On INVALID, fix the spec and stage again; leftover staged files are harmless.

## 5. Render the workspace

```bash
python3 $R/render-workspace.py <scratchpad>/spec.json <scratchpad>/ws-<id>
```

Show the user SOUL.md and the AGENTS.md role section.

**Gate:** the user approves the config additions and the workspace text, and says to apply (this restarts the gateway).

## 6. Apply

```bash
$R/oc-remote.sh --attach workspace.tar=<scratchpad>/ws-<id>/workspace.tar [--attach avatar=<image>] scaffold-workspace.sh <id> [<avatar-file-name>]
$R/oc-remote.sh apply-config.sh <staged-path>
```

Scaffold first so the workspace exists when the gateway loads the agent. If `apply-config.sh` exits 3 (low RAM), ask before rerunning with `FORCE_LOW_MEM=1`. If it exits 4, the live config changed since step 4: stage again and show the user the new additions. If the gateway is not active and ready afterwards, show the warnings and offer `rollback.sh --yes <backup>`.

## 7. Smoke test

Ask the user to post in the new topic and to @mention the bot in another topic. If it stays silent, work through "Bot does not answer" in `openclaw-ops/references/troubleshooting.md`.

## 8. Team docs

With the user's OK:

```bash
$R/oc-remote.sh team-doc.py <id> "<name>" "<role>" "@<botUsername>" "<topicName> (<topicId>) to <first name>"
```

Then remind the user to update any notes they keep about the team (for example Claude memory), and report: what was added, the backup path, and the rollback command.
