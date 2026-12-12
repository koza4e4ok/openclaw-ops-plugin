import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "scripts" / "guard.py"
CLEAN_ENV = {
    k: v
    for k, v in os.environ.items()
    if k
    not in (
        "OPENCLAW_STATE_DIR",
        "OPENCLAW_HOME",
        "OPENCLAW_OPS_GUARD",
        "GUARD_EXTRA_PATHS",
    )
}
CLEAN_ENV["OPENCLAW_OPS_CONFIG"] = "/nonexistent/config.env"


def run(tool: str, env: dict[str, str] | None = None, **tool_input: str) -> str | None:
    event = {"tool_name": tool, "tool_input": tool_input}
    r = subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=True,
        env={**CLEAN_ENV, **(env or {})},
    )
    if not r.stdout:
        return None
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]


class GuardTest(unittest.TestCase):
    def test_denies(self) -> None:
        for cmd in [
            "ssh host 'cat /home/openclaw/.openclaw/secrets/sentry/token'",
            "ssh host 'grep -r token ~/.openclaw/credentials/'",
            "ssh host sudo -u openclaw openclaw secrets store get TELEGRAM_BOT_TOKEN_MAIN",
            "cat ~/.ssh/vps-ed25519",
            "pbcopy < x; cat ~/.ssh/id_rsa",
            "ssh host cat /home/openclaw/.openclaw/openclaw.json",
            "ssh host 'jq . ~/.openclaw/openclaw.json.bak-20261021-214308'",
            "cd ~/.openclaw && cat openclaw.json",
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(run("Bash", command=cmd), "deny")
        for path in [
            "/Users/x/.ssh/vps-ed25519",
            "/home/openclaw/.openclaw/openclaw.json",
            "/home/openclaw/.openclaw/openclaw.json.bak-1",
        ]:
            with self.subTest(path=path):
                self.assertEqual(run("Read", file_path=path), "deny")
        for var in ("OPENCLAW_STATE_DIR", "OPENCLAW_HOME"):
            with self.subTest(var=var):
                self.assertEqual(
                    run(
                        "Read",
                        env={var: "/srv/claw"},
                        file_path="/srv/claw/openclaw.json",
                    ),
                    "deny",
                )

    def test_allows(self) -> None:
        for cmd in [
            "ssh -i ~/.ssh/vps-ed25519 -o IdentitiesOnly=yes root@host bash -s < script.sh",
            "scripts/oc-remote.sh inspect.py summary",
            "ssh host ls -la /home/openclaw/.openclaw/secrets",
            "cat ~/.ssh/vps-ed25519.pub",
            "OPENCLAW_CONFIG_PATH=/x/staging/openclaw.a.json openclaw config validate",
            "git status",
            "cat src/config/fixtures/openclaw.json",
            "jq .agents test/openclaw.json",
        ]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(run("Bash", command=cmd))
        for path in [
            "/Users/x/.ssh/vps-ed25519.pub",
            "/Users/x/openclaw-ops-plugin/skills/new-bot/SKILL.md",
            "/Users/x/src/openclaw/fixtures/openclaw.json",
            "/tmp/openclaw.json",
        ]:
            with self.subTest(path=path):
                self.assertIsNone(run("Read", file_path=path))

    def test_extra_paths(self) -> None:
        env = {"GUARD_EXTRA_PATHS": "/etc/mybot.token:vendor/creds.json"}
        self.assertEqual(
            run("Bash", env=env, command="ssh host sudo cat /etc/mybot.token"), "deny"
        )
        self.assertEqual(run("Read", env=env, file_path="/x/vendor/creds.json"), "deny")
        self.assertIsNone(run("Bash", command="ssh host sudo cat /etc/mybot.token"))

    def test_extra_paths_from_config_file(self) -> None:
        cfg = Path(self._testMethodName + ".env")
        try:
            cfg.write_text("GUARD_EXTRA_PATHS=/etc/mybot.token\n")
            env = {"OPENCLAW_OPS_CONFIG": str(cfg.resolve())}
            self.assertEqual(
                run("Bash", env=env, command="ssh host cat /etc/mybot.token"), "deny"
            )
        finally:
            cfg.unlink(missing_ok=True)

    def test_off_switch(self) -> None:
        self.assertIsNone(
            run("Bash", env={"OPENCLAW_OPS_GUARD": "off"}, command="cat ~/.ssh/id_rsa")
        )


if __name__ == "__main__":
    unittest.main()
