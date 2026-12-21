import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REMOTE = Path(__file__).resolve().parent.parent / "scripts" / "remote"
sys.path.insert(0, str(REMOTE / "lib"))
spec_ = importlib.util.spec_from_file_location("stage_model", REMOTE / "stage-model.py")
sm = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(sm)

OPENCLAW = """#!/bin/sh
case "$*" in
  *"infer model run"*bad*) echo '{"ok": false, "error": {"message": "limit for github_pat_abc123"}}'; exit 1 ;;
  *"infer model run"*@*) echo '{"ok": false, "error": "profile suffix sent"}'; exit 1 ;;
  *"infer model run"*) echo '{"ok": true}' ;;
esac
"""


def entries() -> dict:
    return {"main": {"model": {"primary": "a/x", "fallbacks": ["b/y"]}}, "new": {}}


class SetModelTest(unittest.TestCase):
    def test_changes_only_what_is_named(self) -> None:
        for value, primary, fallbacks in (
            ("a/z", "a/z", ["b/y"]),
            (",c/q@c:default,d/r", "a/x", ["c/q@c:default", "d/r"]),
            ("a/z,c/q", "a/z", ["c/q"]),
        ):
            with self.subTest(value=value):
                e = entries()
                sm.set_model(e, f"main={value}")
                self.assertEqual(
                    e["main"]["model"], {"primary": primary, "fallbacks": fallbacks}
                )

    def test_rejects_bad_input(self) -> None:
        for arg in (
            "ghost=a/x",
            "main",
            "main=",
            "main=x",
            "main=a/x,,b/y",
            "new=,a/x",
        ):
            with self.subTest(arg=arg), self.assertRaises(SystemExit):
                sm.set_model(entries(), arg)

    def test_add_models(self) -> None:
        config = {"models": {"providers": {"a": {"models": [{"id": "x"}]}}}}
        self.assertEqual(sm.add_models(config, {"a": [{"id": "z"}]}), ["a/z"])
        for extra in ({"a": [{"id": "x"}]}, {"nope": [{"id": "x"}]}, {"a": [{}]}):
            with self.subTest(extra=extra), self.assertRaises(SystemExit):
                sm.add_models(config, extra)


class StageModelScriptTest(unittest.TestCase):
    def run_script(self, *args: str) -> tuple[subprocess.CompletedProcess[str], Path]:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        live = tmp / "openclaw.json"
        live.write_text(json.dumps({"agents": {"entries": entries()}}))
        (tmp / "meminfo").write_text("MemAvailable:    1024000 kB\n")
        (tmp / "openclaw").write_text(OPENCLAW)
        (tmp / "openclaw").chmod(0o755)
        # Same layout as on the VM: script.py next to the shared files.
        oc_tmp = tmp / "oc"
        shutil.copytree(REMOTE / "lib", oc_tmp)
        shutil.copy(REMOTE / "stage-model.py", oc_tmp / "script.py")
        r = subprocess.run(
            [sys.executable, str(oc_tmp / "script.py"), *args],
            env={
                **os.environ,
                "PATH": f"{tmp}:{os.environ['PATH']}",
                "OPENCLAW_STATE_DIR": str(tmp),
                "OC_TMP": str(oc_tmp),
                "OC_MEMINFO": str(tmp / "meminfo"),
            },
            capture_output=True,
            text=True,
        )
        return r, tmp

    def test_stages_with_base_hash_and_leaves_live_alone(self) -> None:
        r, tmp = self.run_script("--test", "--thinking", "main=low", "main=a/z@a:p")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("a/z: ok", r.stdout)
        live = (tmp / "openclaw.json").read_bytes()
        self.assertEqual(json.loads(live)["agents"]["entries"], entries())
        staged = next((tmp / "staging").glob("openclaw.models.*.json"))
        main = json.loads(staged.read_text())["agents"]["entries"]["main"]
        self.assertEqual(main["model"], {"primary": "a/z@a:p", "fallbacks": ["b/y"]})
        self.assertEqual(main["thinkingDefault"], "low")
        base = Path(f"{staged}.base").read_text().strip()
        self.assertEqual(base, hashlib.sha256(live).hexdigest())

    def test_failed_model_test(self) -> None:
        r, _ = self.run_script("--test", "main=a/bad,b/y")
        self.assertEqual(r.returncode, 3)
        self.assertIn("a/bad: FAILED (limit for <redacted>)", r.stdout)
        self.assertIn("b/y: ok", r.stdout)

    def test_nothing_to_change(self) -> None:
        r, tmp = self.run_script("main=a/x")
        self.assertEqual(r.returncode, 2)
        self.assertFalse((tmp / "staging").exists())


if __name__ == "__main__":
    unittest.main()
