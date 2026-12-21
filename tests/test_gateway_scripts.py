import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REMOTE = Path(__file__).resolve().parent.parent / "scripts" / "remote"

SYSTEMCTL = """#!/bin/sh
case "$*" in
  *restart*) echo restart >> "$STUB_LOG" ;;
  *is-active*) echo active ;;
  *show*) echo abc123 ;;
esac
"""
JOURNALCTL = '#!/bin/sh\necho "$*" >> "$STUB_LOG"\n'
OPENCLAW = '#!/bin/sh\necho "validate" >> "$STUB_LOG"\nexit "${STUB_VALIDATE_RC:-0}"\n'


class Ready(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(self.server.status)
        self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


class GatewayScriptsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.server = HTTPServer(("127.0.0.1", 0), Ready)
        self.server.status = 200
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        self.state = self.tmp / "state"
        (self.state / "staging").mkdir(parents=True)
        self.live = self.state / "openclaw.json"
        self.old = self.config("a/old")
        self.new = self.config("a/new")
        self.live.write_text(self.old)
        self.staged = self.state / "staging" / "openclaw.test.json"
        self.staged.write_text(self.new)
        self.base = Path(f"{self.staged}.base")
        self.base.write_text(hashlib.sha256(self.old.encode()).hexdigest() + "\n")

        self.oc_tmp = self.tmp / "oc"
        shutil.copytree(REMOTE / "lib", self.oc_tmp)
        stubs = self.tmp / "bin"
        stubs.mkdir()
        for name, body in (
            ("systemctl", SYSTEMCTL),
            ("journalctl", JOURNALCTL),
            ("openclaw", OPENCLAW),
        ):
            (stubs / name).write_text(body)
            (stubs / name).chmod(0o755)
        self.log = self.tmp / "calls.log"
        self.log.touch()
        meminfo = self.tmp / "meminfo"
        meminfo.write_text("MemAvailable:    1024000 kB\n")
        self.env = {
            **os.environ,
            "PATH": f"{stubs}:{os.environ['PATH']}",
            "OPENCLAW_STATE_DIR": str(self.state),
            "OC_TMP": str(self.oc_tmp),
            "OC_MEMINFO": str(meminfo),
            "MIN_FREE_MB": "150",
            "FORCE_LOW_MEM": "0",
            "READY_TIMEOUT": "0",
            "STUB_LOG": str(self.log),
        }

    def config(self, model: str) -> str:
        return json.dumps(
            {
                "agents": {"entries": {"main": {"model": {"primary": model}}}},
                "gateway": {"port": self.server.server_port},
                "channels": {"botToken": f"SECRET-{model}"},
            }
        )

    def run_script(
        self, name: str, *args: object, **env: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(REMOTE / name), *map(str, args)],
            env={**self.env, **env},
            capture_output=True,
            text=True,
        )

    def saved(self, kind: str) -> list[Path]:
        return list(self.state.glob(f"openclaw.json.{kind}-*"))

    def assert_untouched(self) -> None:
        self.assertEqual(self.live.read_text(), self.old)
        self.assertNotIn("restart", self.log.read_text())

    def test_apply(self) -> None:
        r = self.run_script("apply-config.sh", self.staged)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.live.read_text(), self.new)
        self.assertEqual(self.saved("bak")[0].read_text(), self.old)
        self.assertIn("gateway: active, ready after", r.stdout)
        self.assertIn("_SYSTEMD_INVOCATION_ID=abc123", self.log.read_text())

    def test_apply_refuses_when_live_changed(self) -> None:
        self.base.write_text("0" * 64 + "\n")
        r = self.run_script("apply-config.sh", self.staged)
        self.assertEqual(r.returncode, 4)
        self.assertIn("changed since", r.stderr)
        self.assert_untouched()

    def test_apply_needs_base_unless_overridden(self) -> None:
        self.base.unlink()
        self.assertEqual(self.run_script("apply-config.sh", self.staged).returncode, 4)
        self.assert_untouched()
        r = self.run_script("apply-config.sh", "--no-base-check", self.staged)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.live.read_text(), self.new)

    def test_apply_refuses_invalid_or_low_memory(self) -> None:
        r = self.run_script("apply-config.sh", self.staged, STUB_VALIDATE_RC="1")
        self.assertEqual(r.returncode, 1)
        r = self.run_script("apply-config.sh", self.staged, MIN_FREE_MB="9999")
        self.assertEqual(r.returncode, 3)
        self.assert_untouched()

    def test_apply_reports_gateway_that_is_not_ready(self) -> None:
        self.server.status = 503
        r = self.run_script("apply-config.sh", self.staged)
        self.assertEqual(r.returncode, 1)
        self.assertIn("NOT READY", r.stdout)
        self.assertIn("undo: oc-remote.sh rollback.sh", r.stdout)

    def test_missing_readyz_endpoint_is_not_a_failure(self) -> None:
        self.server.status = 404
        r = self.run_script("apply-config.sh", self.staged)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("readiness not checked", r.stdout)

    def test_rollback_previews_by_default(self) -> None:
        backup = self.state / "openclaw.json.bak-1"
        backup.write_text(self.new)
        r = self.run_script("rollback.sh", backup)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('model.primary: "a/old" -> "a/new"', r.stdout)
        self.assertIn("change channels.botToken", r.stdout)
        self.assertNotIn("SECRET", r.stdout)
        self.assert_untouched()

    def test_rollback_can_be_undone(self) -> None:
        backup = self.state / "openclaw.json.bak-1"
        backup.write_text(self.new)
        r = self.run_script("rollback.sh", "--yes", backup)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.live.read_text(), self.new)
        saved = self.saved("pre-rollback")[0]
        self.assertIn(f"rollback.sh {saved}", r.stdout)
        saved = saved.rename(self.state / "openclaw.json.pre-rollback-1")
        r = self.run_script("rollback.sh", "--yes", saved)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.live.read_text(), self.old)

    def test_rollback_checks_backup(self) -> None:
        self.assertEqual(
            self.run_script("rollback.sh", "--yes", self.staged).returncode, 2
        )
        backup = self.state / "openclaw.json.bak-1"
        backup.write_text(self.new)
        r = self.run_script("rollback.sh", "--yes", backup, STUB_VALIDATE_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main()
