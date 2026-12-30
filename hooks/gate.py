"""Cross-platform command hook for interactive, single-agent sessions."""

from platform_utils import WINDOWS, configure_stdio, exclusive
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import sys
import tempfile

from guidance import context, excerpt, remember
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
    if WINDOWS and re.fullmatch(
        r"""(?i)(?:Get-Location|(?:Get-Content|Get-ChildItem)(?: -LiteralPath)? (?:[\w.\\:/-]+|'[\w.\\:/ -]+'|"[\w.\\:/ -]+"))""",
        command,
    ):
        return True
    if command in ("git status", "git status --short", "git status -sb"):
        return True
    if re.fullmatch(r"sed -n '?[0-9]+(?:,[0-9]+)?p'? [\w./-]+", command):
        return True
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


def close(s, reason=None):
    s.pop("nonce", None)
    s.pop("permit", None)
    s.pop("latest_text", None)
    st = s.setdefault(FIELD, {})
    st["status"] = "locked"
    if reason:
        s["halted"] = reason
        st.pop("shown", None)
        s.pop("proposal", None)


def prefix(s):
    if WINDOWS:
        return "@'"
    return "printf '登记请求已提交' <<'PLAN_" + s["nonce"] + "'"


def suffix(s):
    return ("'@ | Out-Null # PLAN_" if WINDOWS else "PLAN_") + s["nonce"]


def guide(s):
    text = (
        context(s)
        + "\n当前轮先只读。上次许可不能直接复用。涉及新的停止要求时先冻结相关工作，区分停止观察、停止重试和取消任务。"
    )
    if "nonce" not in s:
        return (
            text
            + "\n"
            + HINT
            + (
                " Windows 下可用 Get-Content -LiteralPath 和 Get-ChildItem。"
                if WINDOWS
                else ""
            )
        )
    if WINDOWS:
        text += "\n用 PowerShell 单引号 here-string，严格保留首行和末行的标识。路径使用正斜线。"
    return text + (
        "\n执行前核对原方案和当前回复。插问、引用、纠正不登记。实质变化先给新方案，末行单写等你确认后执行。"
        "仅本人明确批准后，先用 shell 单独执行下方三行登记。用一行有效 JSON 替换中间行。"
        "quote 逐字引用本轮完整用户消息（含标点，不能节选），scope 和 limits 写实际范围与停点。"
        "files 列出允许 apply_patch 新增或修改的项目相对路径，commands 列出逐条精确批准的 shell 命令，每条只能用一次。"
        "不需要的列表填空数组。删除、移动、外发、付费、发布须有本人专项明确授权，不能从修改许可推导。"
        "示例仅说明字段，按实际操作填写。登记失败保持只读。\n"
        + prefix(s)
        + "\n"
        + '{"quote":"本轮批准原话","scope":"实际批准范围","limits":"限制和停点","files":[],"commands":[]}'
        + "\n"
        + suffix(s)
    )


def decide(s, raw):
    lines = raw.strip().splitlines()
    if (
        len(lines) != 3
        or lines[0] != prefix(s)
        or lines[2] != suffix(s)
        or "\r" in (raw.replace("\r\n", "\n") if WINDOWS else raw)
    ):
        return deny("登记命令格式错误")
    try:
        data = json.loads(lines[1])
        if not isinstance(data, dict):
            raise ValueError
        for k in ("quote", "scope", "limits"):
            v = data.get(k)
            if not isinstance(v, str) or v.strip() in (
                "",
                "实际批准范围",
                "限制和停点",
                "本轮批准原话",
            ):
                raise ValueError
        if data["quote"].strip() != s["latest_text"].strip():
            raise ValueError
        for k in ("files", "commands"):
            if not isinstance(data.get(k), list) or not all(
                isinstance(v, str) and v.strip() for v in data[k]
            ):
                raise ValueError
        if not (data["files"] or data["commands"]):
            raise ValueError
        if len(set(data["commands"])) != len(data["commands"]):
            raise ValueError
        for name in data["files"]:
            if not local(s, name) or Path(name).is_absolute():
                raise ValueError
    except ValueError:
        return deny("登记缺少本轮批准原话、实际范围、停点或具体操作。保持只读。")
    s.pop("nonce")
    s[FIELD]["status"] = "approved"
    s["previous"] = {k: excerpt(data[k]) for k in ("scope", "limits")}
    s["permit"] = {
        "files": [str(Path(p)) for p in data["files"]],
        "commands": data["commands"],
    }
    return {}


def local(s, name):
    root = Path(s["cwd"]).resolve()
    path = root / name
    return (
        path != root
        and ".." not in path.parts
        and path.resolve() == path
        and root in path.parents
    )


def patch_allowed(s, raw):
    if not isinstance(raw, str):
        return False
    lines = raw.strip().splitlines()
    if not lines or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        return False
    paths = []
    for line in lines[1:-1]:
        if not line.lstrip().startswith("*** ") or line == "*** End of File":
            continue
        m = re.fullmatch(r"\*\*\* (?:Update|Add) File: (.+)", line)
        if not m or not local(s, m[1]):
            return False
        root = Path(s["cwd"]).resolve()
        paths.append(str((root / m[1]).relative_to(root)))
    return bool(paths) and set(paths) <= set(s["permit"]["files"])


def handle(s, event, compat=False):
    kind = event["hook_event_name"]
    turn = event.get("turn_id")
    cwd = event.get("cwd")
    if event.get("agent_id") not in (None, event["session_id"]):
        return deny("仅支持单主会话") if kind == "PreToolUse" else {}
    if kind == "Interrupt":
        if not turn or turn == s.get("turn_id"):
            close(s, "宿主中断，待核实实际停点")
        return {}
    if kind == "SessionStart":
        if event.get("source") == "resume":
            close(s)
        if cwd == s.get("cwd") and s.get("origin"):
            return notice(kind, guide(s) if "nonce" in s else context(s))
        return {}
    if not turn or not cwd:
        return deny("缺少主会话信息") if kind == "PreToolUse" else {}
    if kind == "UserPromptSubmit":
        if s.get("cwd") != cwd:
            s.clear()
        close(s)
        prompt = event.get("prompt") or ""
        s.update(turn_id=turn, cwd=cwd, latest_text=prompt)
        command = prompt.strip().rstrip("。！!").lower()
        if re.fullmatch(
            r"(?:请)?(?:先)?(?:停|停一下|停下|停止|暂停|取消|中止|终止)(?:当前任务|本次任务)?|stop|pause|cancel|abort|停止观察|停止监控|停止重试|别再重试|停止派发",
            command,
        ):
            close(s, command)
            return notice(
                kind,
                "请立即暂停指定范围的相关操作。按本次范围核实宿主与远端停点，只停观察或重试时保留原任务。未核实须明说，不自行恢复。",
            )
        remember(s, prompt)
        shown = s[FIELD].get("shown")
        if compat:
            s.pop("latest_text", None)
            return notice(
                kind,
                context(s)
                + "\n兼容模式：遵循既有项目规则和工具权限。遇到冲突遵循原有规则。无需执行任何本工具登记命令。",
            )
        if shown and shown["turn"] != turn:
            s["nonce"] = secrets.token_hex(12)
        return notice(kind, guide(s))
    if turn != s.get("turn_id") or cwd != s.get("cwd"):
        return deny("会话轮次或目录变化") if kind == "PreToolUse" else {}
    if kind == "Stop":
        reason = finish(s, event)
        shown = s[FIELD].get("shown")
        if shown and shown["turn"] == turn:
            s["proposal"] = excerpt(event["last_assistant_message"])
            s.pop("halted", None)
        latest = s.get("latest_text", "")
        close(s)
        if reason:
            s.pop("proposal", None)
            s["latest_text"] = latest
            return {"decision": "block", "reason": reason}
        return {}
    if kind == "PostToolUse":
        s["receipts"] = s.get("receipts", 0) + 1
        return {}
    if kind != "PreToolUse":
        return {}
    tool = re.sub("[^a-z0-9]", "", event.get("tool_name", "").lower())
    args = event.get("tool_input", {})
    if args.get("workdir") not in (None, cwd) or args.get("cwd") not in (None, cwd):
        return deny("操作目录与登记不符")
    if tool in ("read", "readfile", "listdir", "glob", "grep"):
        return {}
    if (
        tool == "applypatch"
        and not locked(s)
        and patch_allowed(s, args.get("command") or args.get("patch"))
    ):
        return {}
    if tool in ("bash", "execcommand", "shell", "shellcommand") and not (
        args.get("tty") or args.get("shell")
    ):
        cmd = args.get("command") or args.get("cmd") or ""
        if read_only(cmd):
            return {}
        if "nonce" in s and cmd.strip().startswith(prefix(s)):
            return decide(s, cmd)
        if not locked(s) and cmd in s["permit"]["commands"]:
            s["permit"]["commands"].remove(cmd)
            return {}
    return deny(
        HINT if locked(s) else "未登记的命令、工具或路径。先查原操作结果，不重发。"
    )


def notice(kind, text):
    return {"hookSpecificOutput": {"hookEventName": kind, "additionalContext": text}}


def compatible(state, data):
    """Advisory only. Never return a tool decision or ask Stop to retry."""
    if data.get("agent_id") not in (None, data.get("session_id")) or not data.get(
        "cwd"
    ):
        return {}
    kind = data["hook_event_name"]
    if kind not in ("UserPromptSubmit", "SessionStart", "Stop", "Interrupt"):
        return {}
    if kind == "UserPromptSubmit":
        prompt = (data.get("prompt") or "").strip()
        if re.fullmatch(
            r"帮我(?:安装|更新|卸载|检查)\s*https://github\.com/longisphotoing-max/codex-understand/?(?:，保留我原来的配置)?[。！!]?",
            prompt,
        ):
            state.clear()
            return notice(
                kind,
                "仅处理用户点名的仓库维护请求。先读该仓库 INSTALL.md，沿用原有权限，不改其他工具或信任设置。",
            )
    response = handle(state, data, compat=True)
    return {} if kind == "Stop" else response


def main(data):
    sid = data.get("session_id")
    if not sid:
        raise ValueError("缺少会话 ID")
    compat = "--compat" in sys.argv[1:]
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / (
        "understand-compat-state" if compat else "understand-state-v2"
    )
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / hashlib.sha256(sid.encode()).hexdigest()
    with path.with_suffix(".lock").open("a") as lock, exclusive(lock):
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        result = compatible(state, data) if compat else handle(state, data)
        with tempfile.NamedTemporaryFile(dir=root, mode="w", delete=False) as tmp:
            json.dump(state, tmp)
        os.replace(tmp.name, path)
        return result


if __name__ == "__main__":
    configure_stdio()
    try:
        data = json.load(sys.stdin)
        print(json.dumps(main(data), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        if (
            isinstance(locals().get("data"), dict)
            and data.get("hook_event_name") == "PreToolUse"
        ):
            print(json.dumps(deny("无法核实会话状态，拒绝执行")))
            sys.exit(0)
        if "--compat" in sys.argv[1:]:
            print("{}")
            sys.exit(0)
        print(str(exc), file=sys.stderr)
        sys.exit(2)
