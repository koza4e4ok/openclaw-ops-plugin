import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

OC_REMOTE = Path(__file__).resolve().parent.parent / "scripts" / "oc-remote.sh"


class OcRemoteTest(unittest.TestCase):
    def remote_script(self, config: str, **env: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            ssh = bin_dir / "ssh"
            ssh.write_text('#!/bin/sh\ncat > "$OC_CAPTURE"\n')
            ssh.chmod(ssh.stat().st_mode | stat.S_IEXEC)
            cfg = Path(tmp) / "config.env"
            cfg.write_text(config)
            capture = Path(tmp) / "remote.sh"
            base = {
                k: v for k, v in os.environ.items() if not k.startswith("OPENCLAW_")
            }
            subprocess.run(
                [str(OC_REMOTE), "health.sh"],
                env={
                    **base,
                    "PATH": f"{bin_dir}:{os.environ['PATH']}",
                    "OPENCLAW_OPS_CONFIG": str(cfg),
                    "OC_CAPTURE": str(capture),
                    **env,
                },
                check=True,
            )
            return capture.read_text()

    def test_exports_state_dir_not_home(self) -> None:
        out = self.remote_script("OPENCLAW_HOST=vm\nOPENCLAW_STATE_DIR=/srv/claw\n")
        self.assertIn("OPENCLAW_STATE_DIR=/srv/claw", out)
        self.assertNotIn("OPENCLAW_HOME", out)

    def test_legacy_home_in_config_is_state_dir(self) -> None:
        out = self.remote_script("OPENCLAW_HOST=vm\nOPENCLAW_HOME=/srv/claw\n")
        self.assertIn("OPENCLAW_STATE_DIR=/srv/claw", out)
        self.assertNotIn("OPENCLAW_HOME", out)

    def test_shell_home_is_not_forwarded(self) -> None:
        out = self.remote_script("OPENCLAW_HOST=vm\n", OPENCLAW_HOME="/home/openclaw")
        self.assertIn("OPENCLAW_STATE_DIR=/home/openclaw/.openclaw", out)
        self.assertNotIn("OPENCLAW_HOME", out)

    def test_sends_shared_files(self) -> None:
        out = self.remote_script("OPENCLAW_HOST=vm\n")
        self.assertIn("$OC_TMP/gateway.sh", out)
        self.assertIn("$OC_TMP/staging.py", out)


if __name__ == "__main__":
    unittest.main()
