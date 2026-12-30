import json
import os
from pathlib import Path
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
        self.env = dict(os.environ, HOME=home.name, CODEX_HOME=home.name)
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
        return msg["hookSpecificOutput"]["additionalContext"].splitlines()[-3:]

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

    def register(self, lines, quote="只批准修改"):
        body = json.dumps(
            {
                "scope": "改文案",
                "limits": "不发布",
                "quote": quote,
                "files": ["draft.md"],
                "commands": ["touch x"],
            }
        )
        return "\n".join([lines[0], body, lines[-1]])

    def test_decision(self):
        lines = self.next_turn()
        cmd = self.register(lines)
        self.assertTrue(self.tool("touch x", "b"))
        self.assertTrue(self.tool(cmd + "; date", "b"))
        self.assertTrue(self.tool(self.register(lines, "引用"), "b"))
        self.assertEqual(self.tool(cmd, "b"), {})
        self.assertTrue(self.tool(cmd, "b"))
        self.assertTrue(self.tool("touch x", "a"))
        self.assertTrue(self.tool("touch y", "b"))
        self.assertEqual(self.tool("touch x", "b"), {})
        self.assertTrue(self.tool("touch x", "b"))
        self.event("Interrupt", "b")
        self.assertTrue(self.tool(cmd, "b"))
        self.assertTrue(self.tool("touch x", "b"))

    def test_scope(self):
        self.assertEqual(self.tool(self.register(self.next_turn()), "b"), {})

        def patch(path):
            return self.event(
                "PreToolUse",
                "b",
                tool_name="apply_patch",
                tool_input={
                    "command": "*** Begin Patch\n*** Add File: "
                    + path
                    + "\n+x\n*** End Patch"
                },
            )

        self.assertEqual(patch("draft.md"), {})
        for path in ["other.md", "../draft.md", "draft.md\n*** Delete File: a"]:
            self.assertTrue(patch(path))
        self.event("Stop", "b", last_assistant_message="已修改")
        self.assertTrue(patch("draft.md"))

    def test_followup(self):
        lines = self.next_turn()
        self.event("UserPromptSubmit", "c", prompt="为什么")
        self.assertTrue(self.tool(self.register(lines), "c"))
        self.assertTrue(self.tool("touch x", "c"))
        self.event("Stop", "c", last_assistant_message="原因如下")
        self.event("UserPromptSubmit", "d", prompt="改为只改标题")
        self.event("Stop", "d", last_assistant_message="一、只改标题\n等你确认后执行。")
        result = self.event("SessionStart", "d", source="compact")
        text = result["hookSpecificOutput"]["additionalContext"]
        for item in ["改文案", "只改标题", "首句直接回答问题", "## 九、验收"]:
            self.assertIn(item, text)
        self.assertNotIn("一、只改文案", text)

    def test_control(self):
        self.next_turn()
        msg = self.event("UserPromptSubmit", "c", prompt="停止")
        self.assertNotIn("Understand V5", str(msg))
        msg = self.event("UserPromptSubmit", "d", prompt="继续")
        self.assertNotIn("PLAN_", str(msg))
        self.assertTrue(self.tool("touch x", "d"))

    def test_correction_relocks(self):
        self.assertEqual(self.tool(self.register(self.next_turn()), "b"), {})
        self.event("UserPromptSubmit", "c", prompt="先只讨论")
        self.assertTrue(self.tool("touch x", "b"))
        self.assertTrue(self.tool("touch x", "c"))

    def test_full_reply(self):
        self.assertTrue(self.tool(self.register(self.next_turn(), "批准"), "b"))

    def test_resume_revokes(self):
        cmd = self.register(self.next_turn())
        data = self.event("SessionStart", "b", source="resume")
        self.assertNotIn("PLAN_", str(data))
        self.assertTrue(self.tool(cmd, "b"))
        self.assertTrue(self.tool("touch x", "b"))

    def test_plan_retry(self):
        self.next_turn()
        self.event("UserPromptSubmit", "c", prompt="使用 model-7 (depth=2)")
        for _ in range(2):
            self.assertEqual(
                self.event("Stop", "c", last_assistant_message=PLAN)["decision"],
                "block",
            )
        msg = self.event("SessionStart", "c", source="compact")
        self.assertNotIn("一、只改文案", str(msg))

    @unittest.skipUnless(os.name == "nt", "Windows native")
    def test_powershell_registration(self):
        for cmd in ["Get-Content -LiteralPath '草稿 一.md'", r"Get-ChildItem .\docs"]:
            self.assertEqual(self.tool(cmd), {})
        lines = self.next_turn()
        cmd = self.register(lines).replace("\n", "\r\n")
        self.assertEqual(self.tool(cmd, "b"), {})
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
            env=self.env,
            check=True,
        )
        self.assertEqual(self.tool("touch x", "b"), {})
