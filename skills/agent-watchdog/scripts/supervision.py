"""Durable control and bounded delivery for a single task."""

import re
import subprocess
import time
from pathlib import Path

import oversight as policy


def control(root):
    for name in ("stop", "pause", "done"):
        if (root / name).exists():
            return {"stop": "stopped", "pause": "paused", "done": "closed"}[name]
    return None


def instruction(data):
    if not data["users"]:
        return None
    msg = data["users"][-1].strip()
    if re.fullmatch(
        r"(?:请|先|请先)?(?:暂停|停止|别继续|不要继续|等我通知|pause|stop)(?:工作|执行|任务|督办|一下)?(?:[，,。！! ].*)?",
        msg,
        re.IGNORECASE,
    ):
        return "PAUSE"
    if re.fullmatch(
        r"(?:请)?(?:取消任务|取消督办|cancel)(?:[，,。！! ].*)?", msg, re.IGNORECASE
    ):
        return "CANCEL"
    return None


def transition(root, state, kind):
    state["delivery"] = kind
    policy.save(root / "progress.json", state)
    policy.audit(root, kind, turn=state.get("turn"), attempt=state.get("count", 0))


def send(cfg, root, state, data, fp, adapter, offset, proof):
    path = Path(cfg["source"])
    for attempt in range(3):
        reason = control(root) or policy.budget(cfg, state)
        if not reason and policy.evidence(cfg) != proof:
            reason = "changed"
        if not reason and path.stat().st_size != offset:
            reason = "changed"
        if not reason and state.get("count", 0) >= cfg.get("max_nudges", 20):
            reason = "limit-nudges"
        if reason:
            return reason
        if not attempt:
            state.update(
                turn=data["turn"], recent=(state.get("recent", []) + [fp])[-4:]
            )
            transition(root, state, "PENDING")
        if control(root):
            return control(root)
        state["count"] = state.get("count", 0) + 1
        transition(root, state, "SENDING")
        try:
            code = adapter.deliver(cfg)
        except (FileNotFoundError, PermissionError):
            # Process never started, so no queue operation was submitted.
            transition(root, state, "FAILED")
            if attempt == 2:
                return "queue-error-review"
            time.sleep(2**attempt)
            continue
        except (OSError, subprocess.TimeoutExpired):
            code = -1
        if code:
            transition(root, state, "UNKNOWN")
            return "queue-unknown"
        transition(root, state, "SENT")
        for _ in range(15):
            time.sleep(2)
            if adapter.started_after(path, data["turn"], offset):
                transition(root, state, "STARTED")
                return "started"
            if control(root):
                break
        transition(root, state, "UNKNOWN")
        return "queued-unconfirmed"
