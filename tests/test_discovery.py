"""Ask the installed Codex host to discover the generated hooks without logging in."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def discover(env, project):
    request = [
        {
            "id": 0,
            "method": "initialize",
            "params": {
                "clientInfo": {"name": "install-check", "version": "1.0"},
                "capabilities": {"experimentalApi": True},
            },
        },
        {"id": 1, "method": "hooks/list", "params": {"cwds": [str(project)]}},
    ]
    proc = subprocess.Popen(
        [shutil.which("codex"), "app-server"],
        cwd=project,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        for msg in request:
            proc.stdin.write((json.dumps(msg) + "\n").encode())
            proc.stdin.flush()
            for line in proc.stdout:
                response = json.loads(line)
                if response.get("id") == msg["id"]:
                    if "error" in response:
                        raise AssertionError(response["error"])
                    break
            else:
                raise AssertionError("Codex app-server closed before hooks/list")
        return response["result"]["data"][0]["hooks"]
    finally:
        proc.stdin.close()
        proc.stdout.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


class NativeDiscovery(unittest.TestCase):
    def test_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / "demo"
            project.mkdir()
            home = root / "中文 home"
            home.mkdir()
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper() not in {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_ORG_ID"}
            }
            env.update(HOME=str(root), CODEX_HOME=str(home), USERPROFILE=str(root))

            def run(*args):
                subprocess.run(
                    [sys.executable, "-I", "-B", ROOT / "install.py", *args],
                    env=env,
                    cwd=project,
                    check=True,
                    timeout=40,
                )

            for mode, size in [("compat", 4), ("full", 6)]:
                run("install", "--mode", mode)
                hooks = discover(env, project)
                ours = [h for h in hooks if "codex-understand-managed" in h["command"]]
                self.assertEqual(len(ours), size)
                self.assertTrue(
                    all(h["enabled"] and h["trustStatus"] == "untrusted" for h in ours)
                )
                run("uninstall")
                self.assertFalse(
                    any(
                        "codex-understand-managed" in h["command"]
                        for h in discover(env, project)
                    )
                )
