"""Shared by the stage-*.py scripts; oc-remote.sh puts it next to the script in $OC_TMP."""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

HOME = os.environ.get("OPENCLAW_STATE_DIR", os.path.expanduser("~/.openclaw"))
CONFIG = os.path.join(HOME, "openclaw.json")
SECRET_VALUE = re.compile(
    r"(sk-|xox[a-z]-|gh[pousr]_|github_pat_|AIza|ya29\.)[A-Za-z0-9_.-]+"
    r"|\d{6,}:[A-Za-z0-9_-]{20,}"
)


def fail(msg: str) -> None:
    print(f"{os.environ.get('OC_SCRIPT', 'stage')}: {msg}", file=sys.stderr)
    sys.exit(2)


def redact_text(text: str) -> str:
    return SECRET_VALUE.sub("<redacted>", text)


def load_live() -> tuple[dict, str]:
    """The live config and the hash apply-config.sh compares it with before swapping."""
    with open(CONFIG, "rb") as f:
        raw = f.read()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def mem_available_mb() -> int:
    with open(os.environ.get("OC_MEMINFO", "/proc/meminfo")) as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 0


def require_mem() -> None:
    avail = mem_available_mb()
    if (
        avail < int(os.environ.get("MIN_FREE_MB", "150"))
        and os.environ.get("FORCE_LOW_MEM") != "1"
    ):
        fail(
            f"MemAvailable {avail} MB is below MIN_FREE_MB; not starting the openclaw CLI to validate. "
            "Rerun with FORCE_LOW_MEM=1 if swap has room."
        )


def write_private(path: str, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def validate(path: str) -> tuple[int, str]:
    r = subprocess.run(
        ["openclaw", "config", "validate"],
        env=dict(os.environ, OPENCLAW_CONFIG_PATH=path),
        capture_output=True,
        text=True,
        timeout=300,
    )
    out = redact_text((r.stdout + r.stderr).strip())
    return r.returncode, "\n".join(out.splitlines()[-40:])


def stage(config: dict, base_sha: str, label: str) -> bool:
    """Write the staged config with its .base hash, validate it, report. True if valid."""
    staging = os.path.join(HOME, "staging")
    os.makedirs(staging, mode=0o700, exist_ok=True)
    path = os.path.join(
        staging, f"openclaw.{label}.{time.strftime('%Y%m%d-%H%M%S')}.json"
    )
    write_private(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    write_private(f"{path}.base", base_sha + "\n")
    code, out = validate(path)
    print("== openclaw config validate")
    print(out or "(no output)")
    print(f"== staged: {path}")
    print("== result: " + ("VALID" if code == 0 else f"INVALID (exit {code})"))
    return code == 0
