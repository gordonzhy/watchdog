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


def limits(cfg):
    mode = cfg.get("budget_mode", "both")
    if mode not in ("tokens", "time", "both"):
        raise ValueError("Invalid budget mode")

    def cap(key, default):
        value = cfg.get(key)
        if value is None:
            return default
        if type(value) is not int or value < 1:
            raise ValueError("Enabled limits must be positive integers")
        return value

    return (
        0 if mode == "time" else cap("max_tokens", MAX_TOKENS),
        0 if mode == "tokens" else cap("max_seconds", MAX_SECONDS),
        cap("max_nudges", 20),
    )


def confirmation(cfg):
    return ":".join(map(str, limits(cfg)))


def describe(cfg):
    count, seconds, nudges = limits(cfg)
    token_text = f"{count:,}" if count else "off"
    duration = (
        f"{seconds // 3600}h {seconds % 3600 // 60}m {seconds % 60}s"
        if seconds
        else "off"
    )
    return (
        f"Target {cfg['target']} | Worker + judge tokens: {token_text} | "
        f"Elapsed time: {duration} | Attempts: {nudges}. "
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


def budget(cfg, state):
    if (
        cfg.get("max_seconds")
        and time.time() - cfg.get("started", cfg["since"]) >= cfg["max_seconds"]
    ):
        return "limit-time"
    if cfg.get("max_tokens"):
        now = tokens(cfg["source"])
        if now is None or now < cfg["baseline_tokens"] + state.get("tokens", 0):
            return "tokens-unknown"
        state["tokens"] = now - cfg["baseline_tokens"]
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
    start = load(root / "baseline.json").get("started")
    active = running(root)
    heartbeat = load(root / "heartbeat.json").get("at")
    total, seconds, count = limits(cfg)
    return {
        "target": root.name,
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
        "delivery": state.get("delivery"),
        "target_tokens": state.get("tokens"),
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
    ratios = [info["attempts"] / info["max_nudges"]]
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
