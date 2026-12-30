"""Manage an isolated Codex Understand installation. Python 3.10+, Windows and POSIX."""

import argparse
import base64
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

SOURCE = Path(__file__).resolve().parent
# -I excludes the script directory. Load the bundled module from this checkout.
sys.path.insert(0, str(SOURCE / "hooks"))
import platform_utils as platform  # noqa: E402

TAG = "codex-understand-managed"
RUNTIME = {
    "platform_utils.py": "hooks/platform_utils.py",
    "__main__.py": "hooks/gate.py",
    "first_plan.py": "hooks/first_plan.py",
    "guidance.py": "hooks/guidance.py",
    "skills/understand/SKILL.md": "skills/understand/SKILL.md",
    "docs/reporting.md": "docs/reporting.md",
    "LICENSE": "LICENSE",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "配置有重复键，未覆盖")
        result[key] = value
    return result


def parse(raw):
    data = json.loads(raw, object_pairs_hook=unique) if raw is not None else {}
    require(
        isinstance(data, dict) and isinstance(data.get("hooks", {}), dict),
        "无法安全合并 hooks.json",
    )
    require(
        all(isinstance(v, list) for v in data.get("hooks", {}).values()),
        "原 Hook 分组格式异常",
    )
    return data


def linked(path):
    if path.is_symlink():
        return True
    if platform.WINDOWS:
        try:
            return bool(
                path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
        except FileNotFoundError:
            return False
    return False


def has_registration(text):
    value = re.sub(r"[\\/]+", "/", text).casefold()
    return TAG in value or "understand-public/hooks/gate.py" in value


def read(path):
    require(not linked(path), "拒绝写入符号链接")
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_nlink == 1, "请先核对文件类型与硬链接")
    return path.read_bytes()


def atomic(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if data is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            if not platform.WINDOWS and path.exists():
                os.fchmod(f.fileno(), path.stat().st_mode & 0o777)
        except BaseException:
            Path(f.name).unlink(missing_ok=True)
            raise
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def archive():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, src in RUNTIME.items():
            raw = read(SOURCE / src)
            require(raw, "缺少运行文件 " + src)
            z.writestr(zipfile.ZipInfo(name), raw)
    return out.getvalue()


def groups(pkg, mode):
    spec = parse(read(SOURCE / "hooks.example.json"))["hooks"]
    command = platform.hook_command(pkg, mode)
    if mode == "compat":
        spec.pop("PreToolUse")
        spec.pop("PostToolUse")
    for units in spec.values():
        for unit in units:
            for handler in unit["hooks"]:
                handler["command"] = command
                if platform.WINDOWS:
                    handler["commandWindows"] = command
    return spec


def detached(current, meta):
    result = copy.deepcopy(current)
    hooks = result.get("hooks", {})
    saved = base64.b64decode(meta["original"]) if meta["original"] is not None else None
    original = parse(saved)
    for event, units in meta["groups"].items():
        existing = hooks.get(event, [])
        for unit in units:
            require(
                existing.count(unit) == 1, "托管条目已变更或重复，请先核对 " + event
            )
            existing.remove(unit)
        if not existing and event not in original.get("hooks", {}):
            hooks.pop(event, None)
    if not hooks and "hooks" not in original:
        result.pop("hooks", None)
    return saved if result == original else encode(result)


def transaction(folder, target, prior, new, meta):
    manifest = folder / "manifest.json"
    require(read(target) == prior, "检测到并发修改，已停止")
    if prior is not None:
        atomic(folder / ("backup-" + digest(prior) + ".json"), prior)
    marker = folder / "pending.json"
    atomic(
        marker,
        encode(
            {"before": digest(prior or b""), "after": digest(new or b""), "meta": meta}
        ),
    )
    if read(target) != prior:
        marker.unlink()
        raise ValueError("写入前配置改变，已停止")
    atomic(target, new)
    require(read(target) == new, "写入结果未知，请检查备份")
    atomic(manifest, encode(meta) if meta else None)
    marker.unlink()


def package_path(folder, meta):
    key = meta["version"]
    require(
        len(key) == 64 and all(c in "0123456789abcdef" for c in key), "安装记录损坏"
    )
    return folder / (key + ".pyz")


def legacy_groups(current):
    """Only recognize complete, unmodified public examples."""
    six = parse(read(SOURCE / "hooks.example.json"))["hooks"]
    four = copy.deepcopy(six)
    for event in ("SessionStart", "PostToolUse"):
        four.pop(event)
    four["UserPromptSubmit"][0]["hooks"][0].pop("additionalContextLimit")
    four["Interrupt"][0]["hooks"][0]["timeout"] = 5
    for groups in (six, four):
        if all(
            current.get("hooks", {}).get(k, []).count(v[0]) == 1
            for k, v in groups.items()
        ):
            return groups
    return None


def manage(args, home, folder, target):
    manifest = folder / "manifest.json"
    old = read(target)
    current = parse(old)
    marker = folder / "pending.json"
    if read(marker):
        pending = json.loads(read(marker))
        actual = digest(old or b"")
        require(
            actual in (pending["before"], pending["after"]),
            "未完成事务与当前配置不符，保留现场",
        )
        if actual == pending["after"]:
            m = pending["meta"]
            atomic(manifest, encode(m) if m else None)
        marker.unlink()
    meta = json.loads(read(manifest) or b"null")
    original = old
    if meta:
        require(meta["target"] == str(target), "安装范围不匹配")
        original = detached(current, meta)
        pkg = package_path(folder, meta)
        require(digest(read(pkg) or b"") == meta["version"], "安装包被修改，保留现场")
    legacy = None if meta else legacy_groups(current)
    if legacy:
        require(args.action != "install", "已找到旧版示例，请用 update 保留完整模式")
        if args.action == "status":
            print("已发现旧版示例，尚未托管")
            return
        original = detached(current, {"original": None, "groups": legacy})
    # Detect legacy or duplicate registrations without changing other tools.
    require(
        not has_registration((original or b"").decode()),
        "发现另一份 Understand 注册，未合并",
    )
    if args.action == "status":
        print("已登记 " + meta["mode"] + "，信任状态请看 /hooks" if meta else "未安装")
        return
    if args.action == "uninstall":
        if not meta and not legacy:
            print("未安装，无需卸载")
            return
        transaction(folder, target, old, original, None)
        print("已解除注册。为兼容未退出的会话，保留旧包、备份和状态。请重启 Codex。")
        return
    require(meta or legacy or args.action == "install", "未安装，请先 install")
    if legacy:
        require(args.mode in (None, "full"), "旧版更新保留完整模式。切换前请先卸载")
    mode = args.mode or (meta["mode"] if meta else ("full" if legacy else "compat"))
    require(not meta or mode == meta["mode"], "切换模式前请先卸载当前模式")
    if args.project:
        require(
            not has_registration((read(home / "hooks.json") or b"").decode()),
            "用户级已启用，不重复注册",
        )
    else:
        require(
            not any((home / TAG).glob("project-*/manifest.json")),
            "已有项目级安装，不叠加全局配置",
        )
    for toml in {home / "config.toml", target.with_name("config.toml")}:
        if toml.exists():
            require(
                not has_registration(toml.read_text(encoding="utf-8-sig")),
                "检测到内联注册，请先核对",
            )
    cli = shutil.which("codex")
    require(cli, "找不到 Codex CLI，请先安装并检查 PATH")
    print(subprocess.check_output([cli, "--version"], text=True, timeout=10).strip())
    raw = archive()
    version = digest(raw)
    dest = folder / (version + ".pyz")
    desired = groups(dest, mode)
    if meta and meta["groups"] == desired:
        print("同版已安装，无需重复注册")
        return
    require(not meta or args.action == "update", "已有安装，请使用 update")
    require(read(dest) in (None, raw), "目标包已被改动")
    if not dest.exists():
        atomic(dest, raw)
    # Run the actual command in isolation before touching the user's hooks.
    with tempfile.TemporaryDirectory() as tmp:
        probe = {
            "session_id": "probe",
            "turn_id": "one",
            "hook_event_name": "UserPromptSubmit",
            "cwd": tmp,
            "prompt": "查看计划",
        }
        cmd = desired["UserPromptSubmit"][0]["hooks"][0]["command"]
        out = subprocess.check_output(
            platform.probe_command(cmd),
            input=encode(probe),
            cwd=tmp,
            env=dict(os.environ, HOME=tmp, CODEX_HOME=tmp),
            timeout=10,
        )
        require(
            "Understand V5"
            in json.loads(out)["hookSpecificOutput"]["additionalContext"],
            "加载验证失败",
        )
    updated = copy.deepcopy(current)
    hooks = updated.setdefault("hooks", {})
    for event, units in desired.items():
        entries = hooks.setdefault(event, [])
        if meta:
            for before, after in zip(meta["groups"][event], units, strict=True):
                entries[entries.index(before)] = after
        elif legacy and event in legacy:
            entries[entries.index(legacy[event][0])] = units[0]
        else:
            entries.extend(units)
    newmeta = {
        "groups": desired,
        "target": str(target),
        "version": version,
        "mode": mode,
        "original": meta["original"]
        if meta
        else (base64.b64encode(original).decode() if original is not None else None),
    }
    require(detached(updated, newmeta) == original, "配置回读不一致，未写入")
    transaction(folder, target, old, encode(updated), newmeta)
    print("已登记", mode, len(desired), "项。请在 /hooks 审阅并信任，再新开会话。")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "update", "uninstall", "status"])
    parser.add_argument("--mode", choices=["compat", "full"])
    parser.add_argument("--project", type=Path)
    args = parser.parse_args()
    require(sys.version_info >= (3, 10), "需要 Python 3.10+")
    home = (
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .resolve()
    )
    target = home / "hooks.json"
    ident = "user"
    if args.project:
        root = args.project.resolve(strict=True)
        require(root.is_dir() and not linked(root / ".codex"), "需要真实项目目录")
        target = root / ".codex/hooks.json"
        require(target != home / "hooks.json", "项目和用户级配置重叠")
        ident = "project-" + digest(str(root).encode())
    base = home / TAG
    folder = base / ident
    require(not linked(base) and not linked(folder), "托管目录不允许符号链接")
    if (
        not folder.exists()
        and not target.exists()
        and args.action in ("status", "uninstall", "update")
    ):
        require(args.action != "update", "未安装")
        print("没有托管安装")
        return
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (base / ".lock").open("a") as lock, platform.exclusive(lock):
        manage(args, home, folder, target)


if __name__ == "__main__":
    platform.configure_stdio()
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        print("未完成：", error, file=sys.stderr)
        sys.exit(1)
