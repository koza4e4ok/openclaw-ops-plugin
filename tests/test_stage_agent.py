import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["TELEGRAM_GROUP_ID"] = "-1000000000001"
os.environ["OPENCLAW_STATE_DIR"] = "/home/openclaw/.openclaw"
sys.path.insert(0, str(ROOT / "scripts" / "remote" / "lib"))
spec_ = importlib.util.spec_from_file_location(
    "stage_agent", ROOT / "scripts" / "remote" / "stage-agent.py"
)
stage = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(stage)

SPEC = {
    "id": "shinji_ops",
    "name": "Shinji Ikari",
    "emoji": "🤖",
    "theme": "Support engineer",
    "botUsername": "ShinjiIkariOpsBot",
    "topicId": "78",
    "topicName": "Support",
    "model": {
        "primary": "anthropic/claude-sonnet-5-5",
        "fallbacks": ["google/gemini-4-argon"],
    },
    "sendTo": ["main"],
    "addBackFrom": ["main"],
    "roleTitle": "support engineer",
    "persona": "Quiet and careful.",
    "vibe": "Careful",
    "mission": "Answer support questions.",
    "standardResponse": "Answer, then next step.",
    "boundaries": "You never merge or publish.",
    "personality": ["Calm", "Precise"],
    "roleBullets": ["You own support tickets."],
}


class StageAgentTest(unittest.TestCase):
    def test_build(self) -> None:
        aid, entry, account, binding, add_back = stage.build(SPEC, {"main": {}})
        self.assertEqual(aid, "shinji_ops")
        self.assertEqual(
            entry["workspace"], "/home/openclaw/.openclaw/workspace-shinji_ops"
        )
        self.assertEqual(
            entry["tools"],
            {
                "profile": "coding",
                "agentToAgent": {"send": ["main"]},
                "alsoAllow": ["message"],
            },
        )
        patterns = entry["groupChat"]["mentionPatterns"]
        self.assertTrue(re.search(patterns[0], "hey @shinji, look"))
        self.assertTrue(re.search(patterns[1], "@ShinjiIkariOpsBot ping"))
        self.assertEqual(
            account["groups"]["-1000000000001"]["topics"],
            {"78": {"requireMention": False}},
        )
        self.assertEqual(account["botToken"]["id"], "TELEGRAM_BOT_TOKEN_SHINJI_OPS")
        self.assertEqual(
            binding["match"], {"channel": "telegram", "accountId": "shinji_ops"}
        )
        self.assertEqual(add_back, ["main"])

    def test_rejects_bad_input(self) -> None:
        for patch in [
            {"id": "Bad-Id"},
            {"botUsername": "shinji"},
            {"topicId": "x"},
            {"sendTo": ["ghost"]},
        ]:
            with self.subTest(patch=patch), self.assertRaises(SystemExit):
                stage.build({**SPEC, **patch}, {"main": {}})


class RenderWorkspaceTest(unittest.TestCase):
    def test_render(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            spec_path = Path(d) / "spec.json"
            spec_path.write_text(json.dumps(SPEC))
            env = dict(
                os.environ,
                OPENCLAW_OPS_CONFIG=str(Path(d) / "none.env"),
                OWNER_NAME="Owner",
            )
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "render-workspace.py"),
                    str(spec_path),
                    d,
                ],
                env=env,
                check=True,
                capture_output=True,
            )
            soul = (Path(d) / "SOUL.md").read_text()
            agents = (Path(d) / "AGENTS.md").read_text()
            self.assertIn("You are Shinji Ikari, Owner's support engineer.", soul)
            self.assertIn("- Calm\n- Precise", soul)
            self.assertIn('threadId "78"', agents)
            self.assertNotIn("{{", soul + agents)
            self.assertTrue((Path(d) / "workspace.tar").stat().st_size > 0)


if __name__ == "__main__":
    unittest.main()
