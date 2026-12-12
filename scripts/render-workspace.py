#!/usr/bin/env python3
"""Render a new agent's workspace files locally from templates/workspace and a spec.

  render-workspace.py <spec.json> <outdir>

Writes SOUL.md, IDENTITY.md, AGENTS.md, USER.md and .gitignore into <outdir> for review,
plus <outdir>/workspace.tar for scaffold-workspace.sh. AGENTS.md holds only the role and
handoff sections; the VM side appends the shared sections from $TEMPLATE_AGENT.
"""

import datetime
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates" / "workspace"
FILES = {
    "SOUL.md": "SOUL.md",
    "IDENTITY.md": "IDENTITY.md",
    "AGENTS.md": "AGENTS.md",
    "USER.md": "USER.md",
    "gitignore": ".gitignore",
}


def load_config() -> dict[str, str]:
    path = Path(
        os.environ.get(
            "OPENCLAW_OPS_CONFIG", Path.home() / ".config/openclaw-ops/config.env"
        )
    )
    cfg: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            m = re.match(r"^([A-Z_][A-Z0-9_]*)=(.*)$", line.strip())
            if m:
                cfg[m.group(1)] = m.group(2).strip("'\"")
        if "OPENCLAW_HOME" in cfg:
            cfg.setdefault("OPENCLAW_STATE_DIR", cfg.pop("OPENCLAW_HOME"))
    cfg.update(
        {
            k: v
            for k, v in os.environ.items()
            if k in cfg
            or k.startswith("OPENCLAW_")
            or k in ("TELEGRAM_GROUP_ID", "OWNER_NAME")
        }
    )
    return cfg


def bullets(v: object) -> str:
    if isinstance(v, list):
        return "\n".join(f"- {x}" for x in v)
    return str(v)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    spec = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config()

    values = {k: bullets(v) for k, v in spec.items() if isinstance(v, (str, list))}
    values.update(
        {
            "owner": cfg.get("OWNER_NAME", "the owner"),
            "home": cfg.get("OPENCLAW_STATE_DIR", "/home/openclaw/.openclaw"),
            "group": cfg.get("TELEGRAM_GROUP_ID", ""),
            "today": datetime.date.today().isoformat(),
            "avatar": spec.get("avatar", "(none yet)"),
            "vibe": spec.get("vibe", spec.get("theme", "")),
        }
    )

    tar_buf = io.BytesIO()
    missing: set[str] = set()
    with tarfile.open(fileobj=tar_buf, mode="w") as tar:
        for src, dst in FILES.items():
            text = (TEMPLATES / src).read_text()
            text = re.sub(
                r"\{\{(\w+)\}\}",
                lambda m: (
                    values.get(m.group(1)) or missing.add(m.group(1)) or m.group(0)
                ),
                text,
            )
            (out / dst).write_text(text)
            data = text.encode()
            info = tarfile.TarInfo(dst)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    if missing:
        sys.exit(f"render-workspace: spec is missing {', '.join(sorted(missing))}")
    (out / "workspace.tar").write_bytes(tar_buf.getvalue())
    print(f"rendered {', '.join(FILES.values())} and workspace.tar into {out}")


if __name__ == "__main__":
    main()
