---
name: openclaw-health
description: Read-only health report for the OpenClaw VM - gateway state and memory, crash signatures in the journal, failed units, timers, last backup, per-agent DB sizes.
argument-hint: "[--deep]"
---

# OpenClaw health report

Load the `openclaw-ops` skill for the rules. This skill changes nothing on the VM.

```bash
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh preflight.sh
${CLAUDE_PLUGIN_ROOT}/scripts/oc-remote.sh --as-root health.sh $ARGUMENTS
```

`--deep` also checks every agent's session DB with `openclaw doctor`, one CLI start per agent. It stops early when RAM runs low, so mention that it is slower and heavier before running it.

If preflight FAILs, report that first; the health report still runs but may be incomplete.

Report in a few lines, problems first:

- Gateway: active or not, restarts, RSS, and MemAvailable/swap. Flag MemAvailable under `MIN_FREE_MB` or heavy swap.
- Any OOM, `database is locked` or `checkpoint expired` counts in the last 24 h. Point to `references/troubleshooting.md` for the fix, but do not run it without the user's yes.
- Provider errors (`status=402`, `status=429`, spending cap, depleted credits) and agents answered by a fallback model: name the provider, and say when an agent has no fallback from another provider.
- Failed units, and timers whose last run failed or is overdue.
- Missing workspaces, unusually large agent DBs, and piles of config backups or staged files (suggest cleanup; don't delete).

End with "all clear" only if every section was actually checked.
