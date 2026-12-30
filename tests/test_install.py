import json
import zipfile
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOREIGN = {"hooks": [{"type": "command", "command": "echo ok"}]}


class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="中文 demo space ")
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
            encoding="utf-8",
        )
        self.assertEqual(p.returncode != 0, fail, p.stderr)
        return p.stdout

    def hook(self, event, path=None, prompt="查一下文件"):
        group = json.loads((path or self.path).read_text(encoding="utf-8"))["hooks"][
            event
        ][-1]
        handler = group["hooks"][0]
        if os.name == "nt":
            shell = Path(os.environ["SystemRoot"]) / "System32/cmd.exe"
            command = f'"{shell}" /d /s /c "{handler["commandWindows"]}"'
        else:
            command = ["/bin/sh", "-c", handler["command"]]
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
                command, env=self.env, input=json.dumps(body).encode()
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
            json.loads(self.path.read_text(encoding="utf-8"))["hooks"][
                "UserPromptSubmit"
            ][0],
            FOREIGN,
        )
        self.cli("uninstall")
        self.assertEqual(orig, self.path.read_bytes())

    def test_later_edits(self):
        self.cli("install")
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        doc["hooks"]["Stop"].append(FOREIGN)
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        self.cli("uninstall")
        self.assertEqual(
            json.loads(self.path.read_text(encoding="utf-8")),
            {"hooks": {"Stop": [FOREIGN]}},
        )

    def test_conflict(self):
        self.cli("install")
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        doc["hooks"]["Stop"][0]["hooks"][0]["timeout"] = 9
        raw = json.dumps(doc)
        self.path.write_text(raw, encoding="utf-8")
        for action in ("update", "uninstall"):
            self.cli(action, fail=True)
            self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_invalid(self):
        for text in ('{"hooks":{},"hooks":{}}', '{"hooks":true}', "invalid"):
            self.path.write_text(text)
            self.cli("install", fail=True)
            self.assertEqual(self.path.read_text(encoding="utf-8"), text)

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
                json.loads(self.path.read_text(encoding="utf-8")),
                {"hooks": {"Stop": [FOREIGN]}},
            )

    def test_real_upgrade(self):
        old = self.home / "older"
        for name in [
            "install.py",
            "LICENSE",
            "hooks.example.json",
            "hooks",
            "skills",
            "docs",
        ]:
            src = ROOT / name
            if src.is_dir():
                shutil.copytree(src, old / name)
            else:
                old.mkdir(exist_ok=True)
                shutil.copyfile(src, old / name)
        with (old / "docs/reporting.md").open("a", encoding="utf-8") as f:
            f.write("\nOLDER-FIXTURE\n")
        original = json.dumps({"hooks": {"UserPromptSubmit": [FOREIGN]}}).encode()
        self.path.write_bytes(original)
        subprocess.run(
            [sys.executable, "-I", "-B", old / "install.py", "install"],
            env=self.env,
            check=True,
        )
        self.assertIn("OLDER-FIXTURE", str(self.hook("UserPromptSubmit")))
        self.cli("update")
        self.assertNotIn("OLDER-FIXTURE", str(self.hook("UserPromptSubmit")))
        self.cli("uninstall")
        self.assertEqual(original, self.path.read_bytes())

    @unittest.skipUnless(os.name == "nt", "Windows native")
    def test_native_powershell(self):
        for exe in ["powershell.exe", "pwsh.exe"]:
            if not shutil.which(exe):
                if os.environ.get("GITHUB_ACTIONS"):
                    self.fail(exe + " missing")
                continue
            with self.subTest(exe=exe):
                path = self.home / "项目 A"
                path.mkdir(exist_ok=True)
                config = path / ".codex/hooks.json"
                config.parent.mkdir(exist_ok=True)
                orig = json.dumps(
                    {
                        "description": "原有设置",
                        "hooks": {"UserPromptSubmit": [FOREIGN]},
                    },
                    ensure_ascii=False,
                ).encode()
                config.write_bytes(orig)
                for action in ["install", "install", "status", "update", "uninstall"]:
                    subprocess.run(
                        [
                            exe,
                            "-NoProfile",
                            "-NonInteractive",
                            "-File",
                            ROOT / "install.ps1",
                            action,
                            "-Project",
                            path,
                        ],
                        env=self.env,
                        cwd=self.home,
                        check=True,
                        timeout=60,
                    )
                    if action != "uninstall":
                        if os.environ.get("GITHUB_ACTIONS"):
                            cmd = json.loads(config.read_bytes())["hooks"][
                                "UserPromptSubmit"
                            ][-1]["hooks"][0]["commandWindows"]
                            self.assertEqual(
                                Path(cmd.split(chr(34))[1]).resolve(),
                                Path(sys.executable).resolve(),
                            )
                        self.assertIn(
                            "兼容模式", str(self.hook("UserPromptSubmit", config))
                        )
                self.assertEqual(config.read_bytes(), orig)
                self.assertFalse(self.path.exists())

    def test_backslash_conflict(self):
        before = json.dumps(
            {
                "hooks": {
                    "Stop": [
                        {
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": r"python D:\demo\understand-public\hooks\gate.py",
                                }
                            ]
                        }
                    ]
                }
            }
        ).encode()
        self.path.write_bytes(before)
        self.cli("install", fail=True)
        self.assertEqual(self.path.read_bytes(), before)

    @unittest.skipUnless(os.name == "nt", "Windows native")
    def test_directory_junction(self):
        root = self.home / "demo"
        root.mkdir()
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(root / ".codex"), str(self.ch)],
            check=True,
        )
        self.cli("install", "--project", root, fail=True)
        self.assertFalse(self.path.exists())

    def test_packed_windows_line_endings(self):
        self.cli("install")
        bundle = next((self.ch / "codex-understand-managed/user").glob("*.pyz"))
        fixture = self.home / "fixture.pyz"
        with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(fixture, "w") as out:
            for name in src.namelist():
                raw = src.read(name)
                if name.endswith(".md"):
                    raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                out.writestr(name, raw)
        payload = dict(
            hook_event_name="UserPromptSubmit",
            turn_id="one",
            session_id="crlf",
            cwd=str(self.home),
            prompt="检查",
        )
        result = subprocess.check_output(
            [sys.executable, "-I", "-B", fixture, "--compat"],
            input=json.dumps(payload).encode(),
            env=self.env,
        )
        self.assertIn(
            "Understand V5",
            json.loads(result)["hookSpecificOutput"]["additionalContext"],
        )
