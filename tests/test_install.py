import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOREIGN = {"hooks": [{"type": "command", "command": "echo ok"}]}


class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="demo space ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.ch = self.home / ".codex"
        self.ch.mkdir()
        self.path = self.ch / "hooks.json"
        self.env = dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.ch))

    def cli(self, *args, fail=False):
        p = subprocess.run(
            [sys.executable, "-B", ROOT / "install.py", *args],
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode != 0, fail, p.stderr)
        return p.stdout

    def hook(self, event, path=None, prompt="查一下文件"):
        group = json.loads((path or self.path).read_text())["hooks"][event][-1]
        command = group["hooks"][0]["command"]
        body = dict(
            session_id="test",
            turn_id="a",
            cwd=str(self.home),
            hook_event_name=event,
            prompt=prompt,
            tool_name="Bash",
            tool_input={"command": "touch x"},
        )
        return json.loads(
            subprocess.check_output(
                shlex.split(command), env=self.env, input=json.dumps(body).encode()
            )
        )

    def test_clean(self):
        self.cli("install")
        before = self.path.read_bytes()
        self.cli("install")
        self.cli("update")
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotIn("PreToolUse", json.loads(before)["hooks"])
        self.assertIn("Understand V5", str(self.hook("UserPromptSubmit")))
        self.assertIn(
            "INSTALL.md",
            str(
                self.hook(
                    "UserPromptSubmit",
                    prompt="帮我卸载 https://github.com/longisphotoing-max/codex-understand",
                )
            ),
        )
        self.cli("uninstall")
        self.cli("uninstall")
        self.assertFalse(self.path.exists())

    def test_project(self):
        project = self.home / "demo"
        project.mkdir()
        self.cli("install", "--project", project)
        path = project / ".codex/hooks.json"
        self.assertFalse(self.path.exists())
        self.assertIn("兼容模式", str(self.hook("UserPromptSubmit", path)))
        self.cli("install", fail=True)
        self.cli("uninstall", "--project", project)
        self.assertFalse(path.exists())

    def test_full(self):
        self.cli("install", "--mode", "full")
        self.hook("UserPromptSubmit")
        self.assertIn("deny", str(self.hook("PreToolUse")))
        self.cli("uninstall")

    def test_preserve(self):
        orig = json.dumps(
            {"description": "原配置", "hooks": {"UserPromptSubmit": [FOREIGN]}}
        ).encode()
        self.path.write_bytes(orig)
        self.cli("install")
        self.assertEqual(
            json.loads(self.path.read_text())["hooks"]["UserPromptSubmit"][0], FOREIGN
        )
        self.cli("uninstall")
        self.assertEqual(orig, self.path.read_bytes())

    def test_later_edits(self):
        self.cli("install")
        doc = json.loads(self.path.read_text())
        doc["hooks"]["Stop"].append(FOREIGN)
        self.path.write_text(json.dumps(doc))
        self.cli("uninstall")
        self.assertEqual(
            json.loads(self.path.read_text()), {"hooks": {"Stop": [FOREIGN]}}
        )

    def test_conflict(self):
        self.cli("install")
        doc = json.loads(self.path.read_text())
        doc["hooks"]["Stop"][0]["hooks"][0]["timeout"] = 9
        raw = json.dumps(doc)
        self.path.write_text(raw)
        for action in ("update", "uninstall"):
            self.cli(action, fail=True)
            self.assertEqual(self.path.read_text(), raw)

    def test_invalid(self):
        for text in ('{"hooks":{},"hooks":{}}', '{"hooks":true}', "invalid"):
            self.path.write_text(text)
            self.cli("install", fail=True)
            self.assertEqual(self.path.read_text(), text)

    def test_legacy(self):
        hooks = json.loads((ROOT / "hooks.example.json").read_text())["hooks"]
        for count in [6, 4]:
            if count == 4:
                hooks.pop("SessionStart")
                hooks.pop("PostToolUse")
                hooks["UserPromptSubmit"][0]["hooks"][0].pop("additionalContextLimit")
                hooks["Interrupt"][0]["hooks"][0]["timeout"] = 5
            doc = json.loads(json.dumps({"hooks": hooks}))
            doc["hooks"]["Stop"].insert(0, FOREIGN)
            self.path.write_text(json.dumps(doc))
            self.cli("update")
            self.assertIn("deny", str(self.hook("PreToolUse")))
            self.cli("uninstall")
            self.assertEqual(
                json.loads(self.path.read_text()), {"hooks": {"Stop": [FOREIGN]}}
            )
