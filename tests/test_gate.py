import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

GATE = Path(__file__).resolve().parents[1] / "hooks/gate.py"
PLAN = "一、只改文案\n等你确认后执行。"


class Gate(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.env = dict(os.environ, HOME=home.name, CODEX_THREAD_ID="demo")
        self.event("UserPromptSubmit", prompt="改文案")

    def event(self, kind, turn_id="a", **kw):
        data = dict(
            hook_event_name=kind,
            session_id="demo",
            turn_id=turn_id,
            cwd=self.env["HOME"],
            **kw,
        )
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-B", GATE],
                env=self.env,
                input=json.dumps(data).encode(),
            )
        )

    def tool(self, cmd, turn="a"):
        return self.event(
            "PreToolUse", turn, tool_name="Bash", tool_input={"command": cmd}
        )

    def next_turn(self):
        self.event("Stop", last_assistant_message=PLAN)
        msg = self.event("UserPromptSubmit", "b", prompt="只批准修改")
        return msg["hookSpecificOutput"]["additionalContext"].splitlines()[-3]

    def test_read(self):
        self.assertEqual(self.tool("cat README.md"), {})
        for cmd in ["ls && date", "cat x > y", "touch x", "rg --pre cmd x"]:
            self.assertEqual(
                self.tool(cmd)["hookSpecificOutput"]["permissionDecision"], "deny"
            )

    def test_plan(self):
        for bad in ["无标题", "一、甲\n二、乙\n三、丙\n四、丁\n五、戊\n六、己"]:
            result = self.event(
                "Stop", last_assistant_message=bad + "\n等你确认后执行。"
            )
            self.assertEqual(result["decision"], "block")

    def test_model(self):
        self.event("UserPromptSubmit", "b", prompt="使用 model-7 (depth=2)")
        self.assertEqual(
            self.event("Stop", "b", last_assistant_message=PLAN)["decision"], "block"
        )

    def test_decision(self):
        line = self.next_turn()
        body = json.dumps({"scope": "改文案", "limits": "不发布"})
        command = line + "\n" + body + "\nPLAN"
        self.assertTrue(self.tool("touch x", "b"))
        self.assertTrue(self.tool(command + "; date", "b"))
        self.assertEqual(self.tool(command, "b"), {})
        argv = shlex.split(line.split(" <<")[0])
        subprocess.run(
            argv, input=body.encode(), env=self.env, check=True, capture_output=True
        )
        self.assertEqual(self.tool("touch x", "b"), {})
        self.assertTrue(self.tool("touch x", "a"))
        self.assertTrue(
            subprocess.run(
                argv, input=body.encode(), env=self.env, capture_output=True
            ).returncode
        )
        self.event("Interrupt", "b")
        self.assertTrue(self.tool("touch x", "b"))

    def test_new_message_invalidates_registration(self):
        line = self.next_turn()
        self.event("UserPromptSubmit", "c", prompt="为什么")
        self.assertTrue(self.tool(line + "\n{}\nPLAN", "c"))
        self.assertTrue(self.tool("touch x", "c"))
