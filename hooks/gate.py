"""POSIX command hook for interactive, single-agent sessions."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import sys
import tempfile

from first_plan import FIELD, HINT, finish, locked


def deny(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def read_only(command):
    if not re.fullmatch(r'[\w./ @:,=+\-"\x27]+', command):
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    if not words or words[0] not in ("pwd", "ls", "cat", "head", "tail", "rg"):
        return False
    return all(
        not w.startswith("-")
        or w in ("-l", "-a", "-la", "-n", "-i", "-F", "--", "--files")
        for w in words[1:]
    )


def prefix(s):
    return shlex.join(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--decision", s["nonce"]]
    )


def handle(s, event):
    kind = event["hook_event_name"]
    turn = event.get("turn_id")
    cwd = event.get("cwd")
    if kind == "Interrupt":
        s.clear()
        return {}
    if not turn or not cwd or event.get("agent_id") not in (None, event["session_id"]):
        return deny("缺少主会话信息") if kind == "PreToolUse" else {}
    if kind == "UserPromptSubmit":
        if s.get("cwd") != cwd:
            s.clear()
        s.update(turn_id=turn, cwd=cwd, latest_text=event.get("prompt", ""))
        s.pop("nonce", None)
        st = s.setdefault(FIELD, {"status": "locked"})
        text = "核对最新授权。纠正先冻结相关动作，停止优先。"
        if locked(s):
            text += HINT
            shown = st.get("shown")
            if shown and shown["turn"] != turn:
                s["nonce"] = secrets.token_hex(24)
                text += (
                    "\n仅当本人本轮明确批准已展示方案才执行以下单独登记。"
                    "按实际授权替换两项内容。插问、纠正、引用保持只读。\n"
                    + prefix(s)
                    + " <<'PLAN'\n"
                    '{"scope":"实际批准范围","limits":"限制和停点"}\nPLAN'
                )
        return {
            "hookSpecificOutput": {"hookEventName": kind, "additionalContext": text}
        }
    if turn != s.get("turn_id") or cwd != s.get("cwd"):
        return deny("会话轮次或目录变化") if kind == "PreToolUse" else {}
    if kind == "Stop":
        s.pop("nonce", None)
        reason = finish(s, event)
        s.pop("latest_text", None)
        return {"decision": "block", "reason": reason} if reason else {}
    if kind != "PreToolUse" or not locked(s):
        return {}
    tool = re.sub("[^a-z0-9]", "", event.get("tool_name", "").lower())
    args = event.get("tool_input", {})
    if tool in ("read", "readfile", "listdir", "glob", "grep"):
        return {}
    if tool in ("bash", "execcommand", "shell", "shellcommand") and not (
        args.get("tty") or args.get("shell") or args.get("workdir", cwd) != cwd
    ):
        cmd = args.get("command") or args.get("cmd") or ""
        if read_only(cmd):
            return {}
        if "nonce" in s and re.fullmatch(
            re.escape(prefix(s)) + r" <<'PLAN'\n[^\r\n]+\nPLAN\n?", cmd
        ):
            return {}
    return deny(HINT)


def decide(s, token, decision):
    if not token or token != s.get("nonce") or not locked(s):
        raise ValueError("登记已失效")
    for key in ("scope", "limits"):
        value = decision.get(key)
        if not isinstance(value, str) or value.strip() in (
            "",
            "实际批准范围",
            "限制和停点",
        ):
            raise ValueError("请填写实际授权与停点")
    s.pop("nonce")
    s[FIELD].update(
        status="approved",
        approval=s["turn_id"],
        scope=decision["scope"],
        limits=decision["limits"],
    )
    return {"registered": True}


def main(data):
    registration = len(sys.argv) == 3 and sys.argv[1] == "--decision"
    sid = os.environ.get("CODEX_THREAD_ID") if registration else data.get("session_id")
    if not sid:
        raise ValueError("缺少会话 ID")
    root = Path.home() / ".codex" / "understand-state"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / hashlib.sha256(sid.encode()).hexdigest()
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(path.read_text()) if path.exists() else {}
        result = (
            decide(state, sys.argv[2], data) if registration else handle(state, data)
        )
        with tempfile.NamedTemporaryFile(dir=root, mode="w", delete=False) as tmp:
            json.dump(state, tmp)
        os.replace(tmp.name, path)
        return result


if __name__ == "__main__":
    try:
        print(json.dumps(main(json.load(sys.stdin)), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
