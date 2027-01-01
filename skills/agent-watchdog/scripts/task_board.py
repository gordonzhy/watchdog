"""One local Markdown handoff per worker. No model calls or control input."""

import fcntl
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import oversight as policy

MARK = "<!-- watchdog:handoff -->"
TAIL = 16 * 1024 * 1024


def clean(value, limit=400):
    """Flatten untrusted excerpts. Never render links, images or HTML from logs."""
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    text = re.sub(r"(?i)\b(bearer|password|secret|api[_-]?key|access_token)\s*[:= ]+\S+",
                  r"\1 [redacted]", text)
    text = re.sub(r"\b(?:gh[pousr]_|sk-|github_pat_)\S+", "[redacted]", text)
    text = text[:limit] + ("…" if len(text) > limit else "")
    return re.sub(r"([\\`*_{}\[\]<>|~])", r"\\\1", text)


def observe(state, row):
    p = row.get("payload")
    if not isinstance(p, dict):
        return
    if p.get("phase") in ("analysis", "reasoning"):
        return
    kind = p.get("type")
    stamp = clean(row.get("timestamp"), 32)
    if row.get("type") == "response_item" and kind == "function_call":
        if p.get("name") not in ("update_plan", "functions.update_plan"):
            return
        args = p.get("arguments")
        if isinstance(args, str):
            args = json.loads(args)
        steps = args.get("plan") if isinstance(args, dict) else None
        if isinstance(steps, list):
            plan = [[clean(step.get("step"), 240), step.get("status")]
                    for step in steps[:60] if isinstance(step, dict)
                    and clean(step.get("step")) and step.get("status") in
                    ("pending", "in_progress", "completed")]
            if plan:
                state.update(plan=plan, plan_at=stamp)
        return
    if row.get("type") == "response_item" and kind == "message" and p.get("role") == "assistant":
        msg = " ".join(x["text"] for x in p.get("content", [])
                       if isinstance(x, dict) and x.get("type") == "output_text"
                       and isinstance(x.get("text"), str))
    elif row.get("type") == "event_msg":
        if kind in ("task_started", "task_complete", "turn_aborted"):
            state.update(turn=clean(p.get("turn_id"), 64), phase=kind)
        if kind not in ("agent_message", "task_complete"):
            return
        msg = p.get("message") if kind == "agent_message" else p.get("last_agent_message")
    else:
        return
    text = clean(msg)
    history = state.setdefault("history", [])
    if text and (not history or history[-1][1] != text):
        history.append([stamp, text])
        del history[:-8]


def collect(cfg, state):
    """Follow complete records. A newly attached worker starts at its latest turn."""
    with Path(cfg["source"]).open("rb") as stream:
        stat = os.fstat(stream.fileno())
        ident = [stat.st_dev, stat.st_ino]
        offset = state.get("offset", 0)
        fresh = state.get("file") != ident or offset > stat.st_size
        if fresh:
            offset = 0
            state.clear()
        start = max(offset, stat.st_size - TAIL)
        stream.seek(start)
        if start > offset:
            stream.readline(stat.st_size - start)
        data = stream.read(stat.st_size - stream.tell())
        end = data.rfind(b"\n") + 1
        lines = data[:end].splitlines()
        if fresh:
            for i in range(len(lines) - 1, -1, -1):
                if b"task_started" in lines[i]:
                    try:
                        row = json.loads(lines[i])
                        if row["type"] == "event_msg" and row["payload"]["type"] == "task_started":
                            lines = lines[i:]
                            break
                    except (ValueError, KeyError, TypeError):
                        continue
        for line in lines:
            if not any(key in line for key in (b"task_", b"turn_aborted", b"agent_message",
                                               b"update_plan", b"output_text")):
                continue
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    observe(state, row)
            except (ValueError, TypeError):
                continue
        state.update(file=ident, offset=stream.tell() - len(data) + end)


def render(cfg, state, status):
    zh = bool(re.search(r"[\u4e00-\u9fff]", cfg["goal"]))

    def tr(cn, en):
        return cn if zh else en

    plan = state.get("plan", [])
    done = sum(kind == "completed" for _, kind in plan)
    pending = tr("等待工作会话更新", "Awaiting a worker update")
    summary = f"{done}/{len(plan)}" if plan else pending
    if zh:
        status = {
            "configured": "已配置，未启动", "started": "已检测到新轮次",
            "task_started": "工作中", "paused": "已暂停", "stopped": "已停止",
            "resume-requested": "等待恢复", "DONE": "验收通过", "CANCEL": "已取消",
            "WAIT": "等待条件满足", "STALLED": "进展停滞",
            "evidence-required": "待补验收证据", "limit-nudges": "催办轮次已用完",
            "limit-time": "时长已用完", "limit-tokens": "Token 已用完",
        }.get(status, status)
    if state.get("unavailable"):
        status += tr(" · 工作记录不可用，以下为上次快照", " · Worker log unavailable, showing last snapshot")
    lines = [
        "# Watchdog · " + tr("任务进度", "Task progress"),
        "",
        "## " + tr("目标与验收标准", "Goal and acceptance criteria"),
        "",
        clean(cfg["goal"], 4000),
        "",
        "- " + tr("工作会话", "Worker") + f" `{cfg['target']}`",
        "- " + tr("最近督办状态", "Last watch status") + f" **{status}**",
        "- " + tr("最近工作轮次", "Latest worker turn") + " " + state.get("turn", "—")
        + " " + state.get("phase", ""),
        "- " + tr("已尝试催办", "Reminder attempts") + f" {state['attempts']}",
        "- " + tr("页面更新", "Page updated") + " " + state["updated"],
        "",
        "## " + tr("执行计划", "Execution plan") + " · " + summary,
        "",
    ]
    if state.get("plan_at"):
        lines += [state["plan_at"], ""]
    for step, kind in plan:
        prefix = "- [x] " if kind == "completed" else "- [ ] "
        if kind == "in_progress":
            prefix += tr("**进行中** ", "**In progress** ")
        lines.append(prefix + step)
    if len(plan) == 60:
        lines += ["", tr("最多显示 60 步", "Up to 60 steps shown")]
    lines += ["", "## " + tr("近期进展（工作会话自报）", "Recent worker updates"), ""]
    lines += [f"- {stamp} {msg}" for stamp, msg in reversed(state.get("history", []))] or [pending]
    lines += ["", "---", "", tr("上方由 Watchdog 自动更新。请在下方维护交接内容。",
                                "Watchdog updates the section above. Edit the handoff below."), ""]
    manual = tr(
        "## 跨轮交接\n\n- 当前计划与下一步\n- 已完成事项与验收证据\n- 阻塞与待决事项\n\n## 人工备注",
        "## Handoff\n\n- Current plan and next step\n- Completed work and evidence\n- Blockers and decisions needed\n\n## Human notes",
    )
    return "\n".join(lines) + MARK, "\n\n" + manual + "\n\n"


def sync(root, cfg):
    """Keep the editable suffix intact. Board failures must not break supervision."""
    path = root / "TASK.md"
    try:
        with (root / "board.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError("unexpected symlink")
            old = path.read_bytes() if path.exists() else None
            state = policy.load(root / "board.json")
            prior = policy.digest({k: v for k, v in state.items() if k != "offset"})
            try:
                collect(cfg, state)
                state.pop("unavailable", None)
            except OSError:
                state["unavailable"] = True
            status = policy.load(root / "status.json").get("status", "configured")
            for flag in ("done", "stop", "pause"):
                if (root / flag).exists():
                    status = {"done": "closed", "stop": "stopped", "pause": "paused"}[flag]
                    if flag == "done":
                        status = policy.load(root / flag).get("result", status)
                    break
            if status == "paused" and not (root / "pause").exists():
                status = "resume-requested"
            state["status"] = status
            state["attempts"] = policy.load(root / "progress.json").get("count", 0)
            if old is not None and prior == policy.digest({k: v for k, v in state.items() if k != "offset"}):
                policy.save(root / "board.json", state)
                return
            state["updated"] = datetime.now().astimezone().isoformat(timespec="seconds")
            top, notes = render(cfg, state, status)
            if old is not None:
                text = old.decode("utf-8")
                if text.count(MARK) != 1:
                    raise ValueError("missing or duplicate handoff marker")
                notes = text.partition(MARK)[2]
            with tempfile.NamedTemporaryFile(dir=root, delete=False) as tmp:
                tmp.write((top + notes).encode())
            temp = Path(tmp.name)
            try:
                if path.is_symlink() or (path.read_bytes() if path.exists() else None) != old:
                    raise ValueError("concurrent edit")
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
            policy.save(root / "board.json", state)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("TASK.md update deferred:", type(exc).__name__, file=sys.stderr, flush=True)
