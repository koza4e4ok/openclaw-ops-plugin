"""Add a new agent to shared-knowledge/team.md.

  team-doc.py <id> <character> <role> <@bot_username> [<topic text, e.g. "Support (78) to Shinji">]

Appends a row to the first Markdown table and, when topic text is given, adds it to the
"- Topics:" line. Backs the file up as team.md.bak-<timestamp> first. Idempotent per id.
"""

import os
import shutil
import sys
import time

HOME = os.environ.get("OPENCLAW_STATE_DIR", os.path.expanduser("~/.openclaw"))
PATH = os.path.join(HOME, "shared-knowledge", "team.md")


def main() -> None:
    if len(sys.argv) not in (5, 6):
        sys.exit(__doc__)
    aid, character, role, bot = sys.argv[1:5]
    topic = sys.argv[5] if len(sys.argv) == 6 else ""
    for v in (aid, character, role, bot, topic):
        if "|" in v or "\n" in v:
            sys.exit("team-doc: values must not contain '|' or newlines")

    with open(PATH) as f:
        lines = f.read().split("\n")
    if any(line.startswith(f"| {aid} |") for line in lines):
        print(f"team-doc: {aid} already listed; nothing to do")
        return

    last_row = max(
        (i for i, line in enumerate(lines) if line.startswith("|")), default=None
    )
    if last_row is None:
        sys.exit("team-doc: no table found in team.md")
    lines.insert(last_row + 1, f"| {aid} | {character} | {role} | {bot} |")

    if topic:
        for i, line in enumerate(lines):
            if line.startswith("- Topics:"):
                lines[i] = line.rstrip(".") + f"; {topic}."
                break
        else:
            print(
                "team-doc: warning: no '- Topics:' line; topic not added",
                file=sys.stderr,
            )

    shutil.copy2(PATH, f"{PATH}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
    with open(PATH, "w") as f:
        f.write("\n".join(lines))
    print(f"team-doc: added {aid}")


if __name__ == "__main__":
    main()
