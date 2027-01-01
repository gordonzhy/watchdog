"""Local oversight policy. Never execute commands supplied by a target thread."""

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def save(path, record):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf8", delete=False
    ) as f:
        json.dump(record, f, ensure_ascii=False)
    Path(f.name).replace(path)


def tokens(path):
    with Path(path).open("rb") as f:
        f.seek(max(0, os.fstat(f.fileno()).st_size - 16 * 1024 * 1024))
        if f.tell():
            f.readline()
        for line in reversed(f.readlines()):
            if not line.endswith(b"\n"):
                return None
            if b"token_count" not in line:
                continue
            row = json.loads(line)
            p = row["payload"]
            if row["type"] == "event_msg" and p.get("type") == "token_count":
                usage = (p.get("info") or {}).get("total_token_usage") or {}
                value = usage.get("total_tokens")
                return value if type(value) is int and value >= 0 else None
    return None


MAX_TOKENS = 1_000_000_000
MAX_SECONDS = 24 * 3600


DIMENSIONS = ("tokens", "time", "rounds")


def parse_dimensions(value):
    items = [part.strip() for part in value.split(",")]
    if not set(items) <= set(DIMENSIONS) or len(set(items)) != len(items):
        raise ValueError("Select distinct limits from tokens,time,rounds")
    return [key for key in DIMENSIONS if key in items]


def limits(cfg):
    mode = cfg.get("budget_mode", "both")
    if mode == "custom":
        selection = cfg.get("limits")
        if not isinstance(selection, list) or not all(isinstance(k, str) for k in selection):
            raise ValueError("Expected a list of limits")
        enabled = parse_dimensions(",".join(selection))
    elif mode in ("tokens", "time", "both"):
        # Existing configurations always included reminder attempts.
        enabled = {"tokens": ("tokens", "rounds"), "time": ("time", "rounds"),
                   "both": DIMENSIONS}[mode]
    else:
        raise ValueError("Invalid budget mode")

    def cap(key, default):
        value = cfg.get(key)
        if value is None:
            return default
        if type(value) is not int or value < 1:
            raise ValueError("Enabled limits must be positive integers")
        return value

    return (
        cap("max_tokens", MAX_TOKENS) if "tokens" in enabled else 0,
        cap("max_seconds", MAX_SECONDS) if "time" in enabled else 0,
        cap("max_nudges", 20) if "rounds" in enabled else 0,
    )


def rounds_exhausted(cfg, state):
    cap = cfg.get("max_nudges", 20)
    return bool(cap and state.get("count", 0) >= cap)


def confirmation(cfg):
    return ":".join(map(str, limits(cfg)))


def describe(cfg):
    count, seconds, nudges = limits(cfg)
    rounds = str(nudges) if nudges else "off"
    token_text = f"{count:,}" if count else "off"
    duration = (
        f"{seconds // 3600}h {seconds % 3600 // 60}m {seconds % 60}s"
        if seconds
        else "off"
    )
    return (
        f"Target {cfg['target']} | Worker + judge tokens: {token_text} | "
        f"Elapsed time: {duration} | Reminder attempts: {rounds}. "
        "Limits stop future reminders. Active work can continue."
    )


def confirm(cfg, supplied):
    print(describe(cfg), flush=True)
    if supplied is not None:
        return supplied == confirmation(cfg)
    if not sys.stdin.isatty():
        return False
    try:
        return input(
            "Confirm these maximum budgets for this target? [y/N] "
        ).strip().lower() in {
            "y",
            "yes",
            "确认",
        }
    except EOFError:
        return False


def activate(cfg, root, preview=False):
    # Keep evidence freshness tied to init, budgets tied to first authorized start.
    legacy_time = cfg.get("max_seconds")
    cfg = cfg.copy()
    cfg["max_tokens"], cfg["max_seconds"], cfg["max_nudges"] = limits(cfg)
    baseline = root / "baseline.json"
    values = load(baseline)
    if not values and cfg.get("budget_mode") is None:
        if legacy_time:
            values["started"] = cfg["since"]
        if cfg.get("baseline_tokens") is not None:
            values["tokens"] = cfg["baseline_tokens"]
    values.setdefault("started", time.time())
    if cfg["max_tokens"] and "tokens" not in values:
        initial = tokens(cfg["source"])
        if initial is None:
            raise ValueError(
                "Target usage is unavailable. Retry after a token_count event"
            )
        values["tokens"] = initial
    if not preview:
        save(baseline, values)
    cfg["started"] = values["started"]
    cfg["baseline_tokens"] = values.get("tokens")
    return cfg


def reconcile_judge(cfg, state):
    """Credit a late count once, never borrowing usage from a later judge call."""
    pending = state.get("judge_checkpoint")
    if not pending or pending["judge"] != cfg.get("judge"):
        return
    try:
        with Path(pending["path"]).open("rb") as stream:
            stat = os.fstat(stream.fileno())
            if [stat.st_dev, stat.st_ino] != pending["file"]:
                return
            size = stat.st_size - pending["offset"]
            if not 0 < size <= 16 * 1024 * 1024:
                return
            stream.seek(pending["offset"])
            # A partial line at the checkpoint may have since been completed.
            if stream.tell():
                stream.seek(-1, os.SEEK_CUR)
                if stream.read(1) != b"\n":
                    stream.seek(max(0, pending["offset"] - 65536))
                    prefix = stream.read(pending["offset"] - stream.tell())
                    if b"\n" not in prefix:
                        return
                    stream.seek(pending["offset"] - len(prefix.rsplit(b"\n", 1)[1]))
            end = stat.st_size
            latest = pending["before"]
            while stream.tell() < end:
                line = stream.readline(end - stream.tell())
                if not line.endswith(b"\n"):
                    return
                row = json.loads(line)
                payload = row["payload"]
                if row["type"] != "event_msg":
                    break
                kind = payload.get("type")
                if kind == "task_complete":
                    continue
                if kind != "token_count":
                    break
                info = payload.get("info") or {}
                total = (info.get("total_token_usage") or {}).get("total_tokens")
                if type(total) is not int or total < latest:
                    return
                latest = total
            if latest > pending["before"]:
                state["judge_tokens"] = (
                    state.get("judge_tokens", 0) + latest - pending["before"]
                )
                state.pop("judge_checkpoint")
                state.pop("judge_unknown", None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return


def refresh_usage(cfg, state, baseline):
    # Status uses an in-memory copy. Only the locked watcher saves progress.
    if state.get("judge_unknown"):
        reconcile_judge(cfg, state)
    try:
        now = tokens(cfg["source"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    if now is None or now < baseline + state.get("tokens", 0):
        return False
    state["tokens"] = now - baseline
    return True


def budget(cfg, state):
    if (
        cfg.get("max_seconds")
        and time.time() - cfg.get("started", cfg["since"]) >= cfg["max_seconds"]
    ):
        return "limit-time"
    if cfg.get("max_tokens"):
        if not refresh_usage(cfg, state, cfg["baseline_tokens"]):
            return "tokens-unknown"
        if state.get("judge_unknown"):
            return "judge-usage-unknown"
        if state["tokens"] + state.get("judge_tokens", 0) >= cfg["max_tokens"]:
            return "limit-tokens"
    return None


def head(repo):
    return subprocess.run(
        ["git", "-C", repo, "rev-parse", "--verify", "HEAD"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    ).stdout.strip()


def evidence(cfg):
    """CI writes a fresh report for this target and, if configured, HEAD."""
    result = {}
    if cfg.get("repo"):
        sha = head(cfg["repo"])
        result["head"] = sha
        result["commit"] = (
            sha != cfg["base"]
            and subprocess.run(
                [
                    "git",
                    "-C",
                    cfg["repo"],
                    "merge-base",
                    "--is-ancestor",
                    cfg["base"],
                    sha,
                ],
                check=False,
                capture_output=True,
                timeout=10,
            ).returncode
            == 0
        )
    if cfg.get("report"):
        path = Path(cfg["report"])
        try:
            if path.stat().st_size > 1024 * 1024 or path.stat().st_mtime < cfg["since"]:
                return {**result, "report": "stale-or-oversize"}
            data = json.loads(path.read_text())
            if (
                not isinstance(data, dict)
                or data.get("target") != cfg["target"]
                or (cfg.get("repo") and data.get("commit") != result["head"])
            ):
                return {**result, "report": "wrong-target-or-commit"}
            checks = data.get("checks")
            if not isinstance(checks, dict):
                return {**result, "report": "invalid"}
            result["checks"] = {
                name: checks.get(name) is True for name in cfg["require"]
            }
            result["report"] = (
                "pass" if all(result["checks"].values()) else "incomplete"
            )
        except (OSError, ValueError):
            result["report"] = "missing-or-invalid"
    return result


def accepted(proof):
    return proof.get("commit", True) and proof.get("report", "pass") == "pass"


def fingerprint(data):
    # Ignore clocks and whitespace but preserve check counts and commit IDs.
    report = re.sub(r"\s+|\b\d\d:\d\d(?::\d\d)?\b", "", data["reports"][-1])
    return hashlib.sha256(
        (report + json.dumps(data["proof"], sort_keys=True)).encode()
    ).hexdigest()


def record(root, cfg, status):
    path = root / "status.json"
    old = load(path)
    now = int(time.time())
    save(path, {"status": status, "at": now})
    if status in {
        "task_started",
        "input",
        "started",
        "changed",
        "already-claimed",
        "DONE",
        "CANCEL",
    }:
        return
    if old.get("status") == status:
        return
    with (root / "alerts.jsonl").open("a") as f:
        print(json.dumps({"at": now, "status": status}), file=f)
    if cfg.get("notify") and sys.platform == "darwin":
        # Only a UUID prefix and a local status code are shown on the lock screen.
        message = f"Agent Watchdog {root.name[:8]} · {status}"
        try:
            subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e",
                    "on run argv",
                    "-e",
                    'display notification (item 1 of argv) with title "Watchdog"',
                    "-e",
                    "end run",
                    message,
                ],
                check=True,
                capture_output=True,
                timeout=8,
            )
        except (OSError, subprocess.SubprocessError):
            print("notification unavailable", flush=True)


def directory(tid):
    old = Path.home() / ".codex-thread-watch" / tid
    return (
        old if (old / "config.json").exists() else Path.home() / ".agent-watchdog" / tid
    )


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def audit(root, kind, **fields):
    with (root / "events.jsonl").open("a") as f:
        print(json.dumps({"at": int(time.time()), "event": kind, **fields}), file=f)


def running(root):
    if not (root / "lock").exists():
        return False
    with (root / "lock").open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def summary(root):
    state = load(root / "progress.json")
    status = load(root / "status.json")
    cfg = load(root / "config.json")
    baseline = load(root / "baseline.json")
    start = baseline.get("started")
    active = running(root)
    heartbeat = load(root / "heartbeat.json").get("at")
    total, seconds, count = limits(cfg)
    initial = baseline.get("tokens", cfg.get("baseline_tokens"))
    unknown = False
    if total and initial is not None and not (root / "done").exists():
        unknown = not refresh_usage(cfg, state, initial)
    remaining = None
    if total and initial is not None and not unknown and not state.get("judge_unknown"):
        remaining = max(0, total - state.get("tokens", 0) - state.get("judge_tokens", 0))
    return {
        "target": root.name,
        "board_path": str(root / "TASK.md"),
        "board_exists": (root / "TASK.md").is_file(),
        "active": active,
        "heartbeat": heartbeat,
        "stale": bool(active and heartbeat and time.time() - heartbeat > 300),
        "last_check": status.get("at"),
        "status": status.get("status", "configured"),
        "closed": (root / "done").exists(),
        "result": load(root / "done").get("result")
        if (root / "done").exists() and (root / "done").stat().st_size
        else None,
        "paused": (root / "pause").exists(),
        "attempts": state.get("count", 0),
        "max_nudges": count,
        "remaining_rounds": max(0, count - state.get("count", 0)) if count else None,
        "enabled_limits": [
            key for key, cap in zip(DIMENSIONS, (total, seconds, count)) if cap
        ],
        "delivery": state.get("delivery"),
        "target_tokens": None if unknown else state.get("tokens"),
        "target_unknown": unknown,
        "remaining_tokens": remaining,
        "judge_tokens": state.get("judge_tokens", 0),
        "judge_unknown": state.get("judge_unknown", False),
        "max_tokens": total,
        "elapsed_seconds": int(time.time() - start) if start else None,
        "max_seconds": seconds,
    }


def overview():
    for name in [".agent-watchdog", ".codex-thread-watch"]:
        for config in sorted((Path.home() / name).glob("*/config.json")):
            print(json.dumps(summary(config.parent)))


def thresholds(root, cfg):
    if not cfg.get("started"):
        return
    info = summary(root)
    ratios = []
    if info["max_nudges"]:
        ratios.append(info["attempts"] / info["max_nudges"])
    if info["max_seconds"]:
        ratios.append(info["elapsed_seconds"] / info["max_seconds"])
    if info["max_tokens"]:
        ratios.append(
            ((info["target_tokens"] or 0) + info["judge_tokens"]) / info["max_tokens"]
        )
    percent = int(max(ratios) * 100)
    level = max((x for x in [50, 80, 95] if x <= percent), default=0)
    path = root / "warning.json"
    if level > load(path).get("level", 0):
        save(path, {"level": level})
        record(root, cfg, f"budget-{level}%")
