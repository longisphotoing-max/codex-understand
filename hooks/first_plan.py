"""New interactive sessions: read-only until a separate reply approves a shown proposal."""

from __future__ import annotations
import hashlib
import re


FIELD = "first_plan_v1"
END = "等你确认后执行。"
HINT = (
    "【当前只读】新会话先完整判断、按需只读咨询。只读问题直接答。方案用一、二、三等编号，最多五个一级标题。"
    "每个关键问题讲透做法、影响和取舍，正文可分段、列点或用表格。保留用户指定的模型、参数和独立阶段。执行方案末行单写“等你确认后执行。”然后结束。"
    "用户另轮明确同意才可做。读文件用 cat、head、tail、rg、ls 。"
)


def top_titles(text):
    """Count peer sections, not nested lists, quoted material or fenced examples."""
    marks, headings = [], []
    fence = ""
    for row in text.splitlines():
        if fence:
            if re.fullmatch(
                r" {0,3}" + re.escape(fence) + re.escape(fence[0]) + r"*\s*", row
            ):
                fence = ""
            continue
        edge = re.match(r" {0,3}(\x60{3,}|~{3,})", row)
        if edge:
            fence = edge[1]
            continue
        if row.startswith(("    ", "\t", ">")):
            continue
        line = row.strip()
        match = re.match(r"^(#{1,6})\s+(.+)", line)
        body = (match[2] if match else line).lstrip("*").strip()
        if match:
            headings.append((len(match[1]), body))
        if re.match(r"^[一二三四五六七八九十百]+、\s*\S", body):
            marks.append((len(match[1]) if match else 0, body))
    if not marks:
        if not headings:
            return []
        level = min(n for n, _ in headings)
        return [t for n, t in headings if n == level]
    level = min(n for n, _ in marks)
    if level:
        return [t for n, t in headings if n == level]
    return [t for n, t in marks if n == 0]


def locked(s):
    return FIELD in s and s[FIELD].get("status") != "approved"


def specified(text):
    """Explicit public model names next to a model/call declaration. Never extract credentials."""
    result = []
    text = text.replace(chr(92), "")
    for m in re.finditer(
        r"(?i)(?:模型|model|调用?|使用|切换到|换成|选用)\s*(?:[=:：]\s*)?(?:[A-Za-z]+\s+)?[\x60“「]?([a-z][a-z0-9_.-]*-[a-z0-9_.-]*\d[a-z0-9_.-]{0,60})(?![\w./-])",
        text,
    ):
        name = m[1].rstrip(".")
        if len(name) > 64 or re.search(
            r"(?i)^(?:sk-|key-|token-|api-)|secret|password|token|credential|[a-z0-9]{25}",
            name,
        ):
            continue
        result.append(name)
        option = re.match(
            r"[\x60”」]?\s*[（(]([a-zA-Z_]+(?:\s+|\s*[=:]\s*)(?:on|off|true|false|[0-9.]+))[）)]",
            text[m.end() :],
            re.I,
        )
        if option:
            result.append(option[1])
    return result


def finish(s, event):
    if event.get("agent_id") not in (None, event.get("session_id")):
        return
    text = (event.get("last_assistant_message") or "").strip()
    if not text:
        return
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    titles = top_titles(text)
    proposal = lines[-1].strip("*。") == END[:-1]
    if not proposal and not (
        len(titles) > 5 and (locked(s) or "方案" in text or "一、" in text)
    ):
        return
    s[FIELD] = {"status": "locked"}
    if (
        len(titles) > 5
        or not proposal
        or not titles
        or any(not title.startswith(n + "、") for n, title in zip("一二三四五", titles))
    ):
        return "方案格式失败。保持只读。用一、二、三等顺序编号，最多五个一级标题，按问题重写并讲清关键影响，保留完整步骤。执行方案末行单写“等你确认后执行。”"
    missing = [
        x
        for x in specified(s.get("latest_text", ""))
        if x.casefold() not in text.casefold()
    ]
    if missing:
        return (
            "方案未展示原话指定的模型或参数，请核原文补全并保持各独立阶段。只重写方案，不执行。缺项："
            + "、".join(missing)
        )
    s[FIELD]["shown"] = dict(
        turn=event.get("turn_id") or s.get("turn_id"),
        cwd=s.get("cwd"),
        sha256=hashlib.sha256(text.encode()).hexdigest(),
    )
