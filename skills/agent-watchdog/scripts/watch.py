"""Watch one local Codex rollout. Python 3.10+, POSIX, no third-party packages."""

import argparse
import fcntl
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import codex_adapter as adapter
import oversight as policy
import supervision as sup
import task_board
from codex_adapter import changed, classify, locate, snapshot


def check(cfg, root, dry=False):
    if control := sup.control(root):
        return control
    path = Path(cfg["source"])
    progress = root / "progress.json"
    state = policy.load(progress)
    limit = policy.budget(cfg, state)
    if not dry and cfg.get("max_tokens"):
        policy.save(progress, state)
    if limit:
        return limit
    status, data = snapshot(path)
    if not data:
        return status
    offset = path.stat().st_size
    last = root / "last"
    key = data["turn"]
    stamp = policy.digest(data)
    resumed = policy.load(root / "resume.json")
    override = resumed.get("stamp") == stamp
    unlocked = bool(
        data.get("user_stamp") and data["user_stamp"] == resumed.get("user_stamp")
    )
    answer = sup.instruction(data)
    if answer == "PAUSE" and (override or unlocked):
        answer = None
    if not answer:
        if (last.exists() and last.read_text() == key) or state.get("turn") == key:
            if state.get("delivery") in ("UNKNOWN", "SENDING", "SENT"):
                return "queue-unknown"
            if state.get("delivery") in ("FAILED", "PENDING"):
                return "queue-error-review"
            return "already-claimed"
        proof = policy.evidence(cfg)
        sample = {**data, "proof": proof}
        fp = policy.fingerprint(sample)
        marker = policy.digest(sample)
        if not override:
            if state.get("wait") == marker:
                return state.get("wait_reason", "WAIT")
            if fp in state.get("recent", []):
                return "stalled"
            if (
                len(data["reports"]) == 2
                and data["reports"][0] == data["reports"][1]
                and not proof
            ):
                return "repeated-report"
        if override or unlocked:
            sample["resumed"] = True
        try:
            answer = classify(cfg, sample)
        finally:
            if not dry and "judge_delta" in sample:
                delta = sample["judge_delta"]
                if delta is None:
                    state["judge_unknown"] = True
                    if "judge_checkpoint" in sample:
                        state["judge_checkpoint"] = sample["judge_checkpoint"]
                else:
                    state["judge_tokens"] = state.get("judge_tokens", 0) + delta
                policy.save(progress, state)
        if policy.evidence(cfg) != proof:
            return "changed"
        if answer in {
            "judge-unsafe",
            "judge-busy",
            "judge-usage-unknown",
            "limit-time",
        }:
            return answer
        if answer == "DONE" and not policy.accepted(proof):
            if not dry:
                state.update(wait=marker, wait_reason="evidence-required")
                policy.save(progress, state)
            return "evidence-required"
    if (
        sup.control(root)
        or snapshot(path) != (status, data)
        or path.stat().st_size != offset
    ):
        return "changed"
    if answer not in ("GO", "WAIT", "DONE", "CANCEL", "PAUSE", "STALLED"):
        return "invalid-answer"
    if answer == "GO":
        limit = policy.budget(cfg, state)
        if limit:
            return limit
        if policy.rounds_exhausted(cfg, state):
            return "limit-nudges"
    if dry:
        return "preview-" + answer
    if answer in ("DONE", "CANCEL"):
        policy.save(root / "done", {"result": answer})
        return answer
    if answer == "PAUSE":
        (root / "resume.json").unlink(missing_ok=True)
        policy.save(root / "pause", {"stamp": stamp})
        return "paused"
    if answer in ("WAIT", "STALLED"):
        state.update(wait=marker, wait_reason=answer)
        policy.save(progress, state)
        if override:
            policy.save(root / "resume.json", {"user_stamp": resumed.get("user_stamp")})
        return answer
    return sup.send(cfg, root, state, data, fp, adapter, offset, proof)


def monitor(cfg, root):
    with (root / "lock").open("a") as lock, Path(cfg["source"]).open("rb") as stream:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (root / "stop").exists():
            return
        cfg = policy.activate(cfg, root)
        task_board.sync(root, cfg)
        policy.audit(root, "RUN", version=2, config=policy.digest(cfg))
        stream.seek(0, 2)
        end = stream.tell()
        if end:
            stream.seek(max(0, end - adapter.LIMIT))
            tail = stream.read()
            if not tail.endswith(b"\n"):
                stream.seek(end - len(tail) + tail.rfind(b"\n") + 1)
        board_version = None
        due = heartbeat = 0
        while not (root / "done").exists() and not (root / "stop").exists():
            if time.monotonic() >= heartbeat:
                policy.save(root / "heartbeat.json", {"at": int(time.time())})
                heartbeat = time.monotonic() + 15
            try:
                previous = stream.tell()
                event = changed(stream)
                try:
                    board_stat = (root / "TASK.md").lstat()
                    version = (board_stat.st_ino, board_stat.st_mtime_ns, board_stat.st_size)
                except OSError:
                    version = None
                if stream.tell() != previous or version != board_version:
                    task_board.sync(root, cfg)
                board_version = version
                if (root / "wake").exists():
                    (root / "wake").unlink(missing_ok=True)
                    due = 0
                if event or time.monotonic() >= due:
                    result = check(cfg, root)
                else:
                    result = None
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                result = "error-" + type(exc).__name__
            if result:
                policy.thresholds(root, cfg)
                policy.record(root, cfg, result)
                task_board.sync(root, cfg)
                print(time.strftime("%F %T"), result, flush=True)
                due = time.monotonic() + cfg["interval"]
                if result in (
                    "DONE",
                    "CANCEL",
                    "stopped",
                    "limit-time",
                    "limit-tokens",
                    "limit-nudges",
                ):
                    return
            if cfg.get("max_seconds"):
                remaining = cfg["started"] + cfg["max_seconds"] - time.time()
                if remaining <= 0:
                    policy.record(root, cfg, "limit-time")
                    task_board.sync(root, cfg)
                    return
                time.sleep(min(remaining, 2))
            else:
                time.sleep(2)


def agent(root, label, home, cfg):
    return {
        "Label": label,
        "ProgramArguments": [
            sys.executable,
            str(root / "watch.py"),
            "--service-config",
            policy.digest(cfg),
            "--confirm-budget",
            policy.confirmation(cfg),
            "run",
            root.name,
        ],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 60,
        "WorkingDirectory": str(root),
        "EnvironmentVariables": {"CODEX_HOME": str(home), "PATH": os.environ["PATH"]},
        "StandardOutPath": str(root / "watch.log"),
        "StandardErrorPath": str(root / "error.log"),
    }


def batch(file):
    rows = json.loads(Path(file).read_text())
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty task list")
    commands = []
    for row in rows:
        if not isinstance(row, dict) or not set(row) <= {
            "target",
            "judge",
            "goal",
            "interval",
            "budget_mode",
            "limits",
            "max_seconds",
            "max_tokens",
            "max_nudges",
            "repo",
            "report",
            "require",
            "notify",
        }:
            raise ValueError("Invalid batch fields")
        argv = ["init", str(uuid.UUID(row["target"]))]
        for name, value in row.items():
            if name == "target":
                continue
            if name == "notify":
                if type(value) is not bool:
                    raise ValueError("notify must be a boolean")
                if value:
                    argv.append("--notify")
                continue
            if name == "require" and not isinstance(value, list):
                raise ValueError("require must be an array")
            for item in value if name == "require" else [value]:
                argv.append("--" + name.replace("_", "-") + "=" + str(item))
        commands.append(argv)
    for cmd in commands:
        main(cmd)


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument(
        "action",
        choices=[
            "pause",
            "resume",
            "retry",
            "reset",
            "report",
            "batch",
            "list",
            "init",
            "preview",
            "run",
            "install",
            "status",
            "stop",
        ],
    )
    parser.add_argument("target", nargs="?")
    parser.add_argument("--service-config", help=argparse.SUPPRESS)
    parser.add_argument("--verified-undelivered", action="store_true")
    parser.add_argument("--judge", type=uuid.UUID)
    parser.add_argument("--goal")
    parser.add_argument("--interval", type=int)
    parser.add_argument("--max-nudges", type=int)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--limits", type=policy.parse_dimensions,
                       help="comma-separated subset of tokens,time,rounds (default all)")
    group.add_argument("--budget-mode", choices=["both", "tokens", "time"],
                       help="legacy selection, always includes rounds")
    parser.add_argument("--confirm-budget", metavar="TOKENS:SECONDS:NUDGES")
    parser.add_argument("--max-seconds", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument("--notify", action="store_true")
    args = parser.parse_args(argv)
    if args.action != "init" and (
        args.notify
        or args.require
        or any(
            v is not None
            for v in (
                args.max_tokens,
                args.max_seconds,
                args.budget_mode,
                args.limits,
                args.max_nudges,
                args.goal,
                args.judge,
                args.interval,
                args.report,
                args.repo,
            )
        )
    ):
        parser.error("Configuration options are only valid for init")
    if args.confirm_budget is not None and args.action not in (
        "run",
        "install",
        "resume",
        "retry",
    ):
        parser.error("This command does not accept a budget confirmation")
    if args.service_config and args.action != "run":
        parser.error("Invalid service option")
    if args.verified_undelivered and args.action != "retry":
        parser.error("Only valid for retry")
    if args.action == "list":
        if args.target:
            parser.error("list takes no target")
        policy.overview()
        return
    if not args.target:
        parser.error("Supply a target UUID or batch manifest")
    if args.action == "batch":
        batch(args.target)
        return
    try:
        tid = str(uuid.UUID(args.target))
    except ValueError:
        parser.error("Expected a target UUID")
    root = policy.directory(tid)
    config = root / "config.json"
    home = (
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .absolute()
    )
    label = (
        "local.codex.thread-watch."
        if root.parent.name == ".codex-thread-watch"
        else "local.agent-watchdog."
    ) + tid
    plist = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    domain = "gui/" + str(os.getuid())
    job = domain + "/" + label
    if args.action == "init":
        if (args.budget_mode == "time" and args.max_tokens is not None) or (
            args.budget_mode == "tokens" and args.max_seconds is not None
        ):
            parser.error("Budget options conflict with the selected mode")
        if args.limits is not None:
            values = (args.max_tokens, args.max_seconds, args.max_nudges)
            for key, value in zip(policy.DIMENSIONS, values):
                if value is not None and key not in args.limits:
                    parser.error(f"Limit not selected: {key}")
        if args.interval is None:
            args.interval = 600
        cli = shutil.which("codex")
        if (
            not cli
            or not args.judge
            or args.judge == args.target
            or not (args.goal or "").strip()
            or args.interval < 1
        ):
            parser.error(
                "Provide codex on PATH, a separate --judge, a --goal and a positive interval"
            )
        if any(
            n is not None and n < 1
            for n in [args.max_nudges, args.max_seconds, args.max_tokens]
        ):
            parser.error("Budget limits must be positive integers")
        if bool(args.report) != bool(args.require) or any(
            not name.strip() for name in args.require
        ):
            parser.error("Use --report with at least one nonempty --require")
        for parent in (
            Path.home() / ".agent-watchdog",
            Path.home() / ".codex-thread-watch",
        ):
            for other in parent.glob("*/config.json"):
                if (other.parent / "done").exists():
                    continue
                existing = policy.load(other)
                if existing.get("judge") == tid or existing.get("target") == str(
                    args.judge
                ):
                    parser.error("A worker cannot be a judge")
        judge_path = locate(home, str(args.judge))
        if not adapter.readonly(judge_path):
            parser.error(
                "Use a dedicated read-only judge with sandbox networking disabled and approval policy never"
            )
        cfg = {
            "since": time.time(),
            "max_nudges": args.max_nudges or 20,
            "budget_mode": args.budget_mode or "both",
            "max_seconds": args.max_seconds or policy.MAX_SECONDS,
            "max_tokens": args.max_tokens or policy.MAX_TOKENS,
            "notify": args.notify,
            "target": tid,
            "judge": str(args.judge),
            "goal": args.goal,
            "interval": args.interval,
            "cli": cli,
            "source": str(locate(home, tid)),
            "home": str(home),
        }
        if args.limits is not None:
            cfg.update(budget_mode="custom", limits=args.limits)
            cfg["max_tokens"], cfg["max_seconds"], cfg["max_nudges"] = policy.limits(cfg)
        if args.repo:
            cfg["repo"] = str(args.repo.resolve())
            cfg["base"] = policy.head(cfg["repo"])
        if args.report:
            cfg.update(report=str(args.report.resolve()), require=args.require)
        root.mkdir(parents=True, exist_ok=True)
        with config.open("x") as file:
            json.dump(cfg, file, ensure_ascii=False)
        task_board.sync(root, cfg)
        print(config)
        print(root / "TASK.md")
        print(policy.describe(cfg))
        return
    if not config.exists():
        parser.error("Target has no configuration")
    if args.action == "install" and sys.platform != "darwin":
        parser.error("LaunchAgent requires macOS")
    if args.action == "stop":
        (root / "stop").touch()
        if plist.exists() and sys.platform == "darwin":
            if (
                subprocess.run(
                    ["launchctl", "print", job], check=False, capture_output=True
                ).returncode
                == 0
            ):
                subprocess.run(["launchctl", "bootout", job], check=True)
            plist.unlink()
        policy.audit(root, "STOP_REQUEST")
        task_board.sync(root, policy.load(config))
        print("Stop requested" if policy.running(root) else "Stopped")
        return
    cfg = policy.load(config)
    if args.action in ("report", "status"):
        print(json.dumps(policy.summary(root), ensure_ascii=False))
        print(policy.describe(cfg))
        if args.action == "report":
            for filename in ("alerts.jsonl", "events.jsonl"):
                if (root / filename).exists():
                    for line in (root / filename).read_text().splitlines()[-20:]:
                        print(line)
        return
    if cfg["target"] != tid or cfg["judge"] == tid or str(home) != cfg["home"]:
        parser.error("Check the target, judge and CODEX_HOME")
    if args.action == "pause":
        (root / "resume.json").unlink(missing_ok=True)
        (root / "pause").touch()
        (root / "wake").touch()
        policy.audit(root, "PAUSE")
        task_board.sync(root, cfg)
        return
    if args.action == "reset":
        if policy.running(root) or plist.exists():
            parser.error("Run stop and wait for the process to exit first")
        archived = root.parent / "archive" / (tid + "-" + str(time.time_ns()))
        archived.parent.mkdir(exist_ok=True)
        root.rename(archived)
        print(archived)
        return
    if (root / "done").exists():
        print("closed")
        return
    if args.service_config and args.service_config != policy.digest(cfg):
        policy.record(root, cfg, "configuration-changed")
        return
    if args.action in ("run", "install") and policy.running(root):
        parser.error("A watcher is already running")
    if args.action in ("run", "install", "resume", "retry"):
        if args.action in ("resume", "retry") and policy.limits(cfg)[0]:
            info = policy.summary(root)
            if info["judge_unknown"] or info["target_unknown"]:
                parser.error("Token usage unresolved. Verify usage before resuming.")
            if info["remaining_tokens"] is not None:
                print("Remaining tokens:", info["remaining_tokens"], flush=True)
                if not info["remaining_tokens"]:
                    parser.error("Token budget exhausted")
        if not policy.confirm(cfg, args.confirm_budget):
            parser.error(
                "Budget confirmation missing or mismatched. Watchdog did not start"
            )
        if not args.service_config:
            policy.audit(
                root,
                "CONFIRMED",
                target=tid,
                version=2,
                action=args.action,
                config=policy.digest(cfg),
                limits=policy.limits(cfg),
            )
    if args.action in ("resume", "retry"):
        _, data = snapshot(Path(cfg["source"]))
        if args.action == "retry":
            if not args.verified_undelivered or policy.running(root) or plist.exists():
                parser.error(
                    "Stop first and verify that the reminder was never delivered"
                )
            state = policy.load(root / "progress.json")
            if (
                not data
                or state.get("turn") != data["turn"]
                or state.get("delivery")
                not in ("PENDING", "FAILED", "UNKNOWN", "SENDING", "SENT")
            ):
                parser.error("This turn is not eligible for retry")
            state.pop("turn")
            state["delivery"] = "RETRY_APPROVED"
            policy.save(root / "progress.json", state)
        if data and (args.action == "resume" or not sup.instruction(data)):
            policy.save(
                root / "resume.json",
                {"stamp": policy.digest(data), "user_stamp": data.get("user_stamp")},
            )
        if args.action == "resume":
            (root / "pause").unlink(missing_ok=True)
        (root / "wake").touch()
        policy.audit(root, args.action.upper())
        task_board.sync(root, cfg)
        print(
            "Watcher notified"
            if policy.running(root)
            else "State updated. Use run or install to start"
        )
        return
    if locate(home, tid) != Path(cfg["source"]):
        parser.error("Worker session path changed")
    if not adapter.readonly(locate(home, cfg["judge"])):
        parser.error("Judge permissions do not meet the requirements")
    if args.action == "preview":
        print(check(policy.activate(cfg, root, preview=True), root, dry=True))
        return
    if not args.service_config:
        (root / "stop").unlink(missing_ok=True)
    if args.action == "install":
        policy.activate(cfg, root, preview=True)
        plist.parent.mkdir(parents=True, exist_ok=True)
        with plist.open("xb") as f:
            plistlib.dump(agent(root, label, home, cfg), f)
        try:
            for src in (__file__, policy.__file__, adapter.__file__, sup.__file__, task_board.__file__):
                shutil.copyfile(src, root / Path(src).name)
            subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
        except Exception:
            plist.unlink()
            raise
    else:
        monitor(cfg, root)


if __name__ == "__main__":
    main()
