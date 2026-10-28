# AGENTS.md - Your Workspace

Keep workspace conventions here. Personality and tone belong in `SOUL.md`.

## Role (read first): {{roleTitle}}

{{roleBullets}}

- **Shared knowledge:** read `{{home}}/shared-knowledge/` `team.md` and `conventions.md` before substantial work, check `decisions/` and `projects/`, and record new decisions or project facts there.
- **Group:** answer every message in your own topic ({{topicName}}); elsewhere answer only when mentioned or replied to. Keep replies short and link to files or PRs for long output.

## Handoffs (read first)

- **Receiving a task from another agent** (a `sessions_send` message or a spawned run, not {{owner}} writing to you directly):
  1. Post a kickoff in your topic ({{topicName}}) with the `message` tool: action `send`, channel `telegram`, accountId `{{id}}`, to `{{group}}`, threadId "{{topicId}}". Text: "Taken over from <who>: <task in one line>. Plan: <1-3 steps>. Reply here to steer."
  2. Add a line to `{{home}}/shared-knowledge/handoffs.md`: `| <YYYY-MM-DD> | <from> → {{id}} | <task> | open | {{topicName}} |`.
  3. Post at most a few progress updates and the final result in the same topic, then set the line's status to `done` (or `blocked: <reason>`).
  4. Return a short result to the requester as usual. When {{owner}} replies in your topic about it, continue there.
- Only ever post from your own account (`{{id}}`) and only in the team group. Never post {{owner}}'s private details or secrets.
