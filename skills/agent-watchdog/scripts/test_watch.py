import json
import os
import plistlib
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import watch


class WatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        home = patch.dict(os.environ, HOME=str(self.root))
        home.start()
        self.addCleanup(home.stop)
        self.path = self.root / "sample.jsonl"
        self.cfg = {
            "home": str(self.root),
            "source": str(self.path),
            "goal": "完成验收",
            "judge": "judge",
            "target": "work",
            "cli": "codex",
        }
        folder = self.root / "sessions/2000/01/01"
        folder.mkdir(parents=True, exist_ok=True)
        self.judge = folder / "rollout-judge.jsonl"
        self.judge.write_text(
            json.dumps({"type": "session_meta", "payload": {"id": "judge"}})
            + "\n"
            + json.dumps(
                {
                    "type": "turn_context",
                    "payload": {
                        "sandbox_policy": {"type": "read-only"},
                        "approval_policy": "never",
                    },
                }
            )
            + "\n"
        )
        with self.judge.open("a") as f:
            print(
                json.dumps(
                    {
                        "type": "event_msg",
                        "payload": {
                            "type": "task_complete",
                            "turn_id": "judge0",
                            "last_agent_message": "WAIT",
                        },
                    }
                ),
                file=f,
            )
        self.event("task_started")
        self.event("task_complete", last_agent_message="还剩一项")

    def event(self, kind, turn="a", **extra):
        with self.path.open("a") as stream:
            print(
                json.dumps(
                    {
                        "type": "event_msg",
                        "payload": dict(type=kind, turn_id=turn, **extra),
                    }
                ),
                file=stream,
            )

    def test_silent(self):
        with patch.object(watch, "classify") as classify:
            for kind in ("task_started", "turn_aborted"):
                self.event(kind)
                self.assertEqual(watch.check(self.cfg, self.root), kind)
            self.event("task_complete", last_agent_message="还剩一项")
            self.assertEqual(watch.check(self.cfg, self.root), "repeated-report")
            classify.assert_not_called()

    def test_partial(self):
        with self.path.open("rb") as stream:
            stream.seek(0, 2)
            with self.path.open("ab") as out:
                out.write(b'{"type":"event_msg","payload":{"type":"task_')
                out.flush()
                self.assertFalse(watch.changed(stream))
                self.assertEqual(watch.snapshot(self.path)[0], "partial")
                out.write(b'complete"}}\n')
            self.assertTrue(watch.changed(stream))
            self.assertFalse(watch.changed(stream))

    def test_preview_reuses_judge(self):
        def fake(args, **kw):
            self.assertEqual(args[1:5], ["exec", "resume", "--remote", "unix://"])
            self.assertEqual(args[-2:], ["judge", "-"])
            Path(args[6]).write_text("GO")

        with patch.object(watch.subprocess, "run", side_effect=fake) as cmd:
            for _ in range(2):
                self.assertEqual(watch.check(self.cfg, self.root, True), "preview-GO")
            self.assertEqual(cmd.call_count, 2)
        self.assertFalse((self.root / "last").exists())

    def test_race(self):
        def advance(*args):
            self.event("task_started", "b")
            return "GO"

        with (
            patch.object(watch, "classify", side_effect=advance),
            patch.object(watch.subprocess, "run") as cmd,
        ):
            self.assertEqual(watch.check(self.cfg, self.root), "changed")
            cmd.assert_not_called()

    def test_decisions(self):
        with patch.object(watch.subprocess, "run") as cmd:
            for answer, expected in [
                ("WAIT", "WAIT"),
                ("GO!", "invalid-answer"),
                ("DONE", "DONE"),
            ]:
                self.event("task_complete", answer, last_agent_message=answer)
                with patch.object(watch, "classify", return_value=answer):
                    self.assertEqual(watch.check(self.cfg, self.root), expected)
            cmd.assert_not_called()
        self.assertTrue((self.root / "done").exists())

    def test_queue_and_ack(self):
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(watch.subprocess, "run") as cmd,
            patch.object(
                watch.time,
                "sleep",
                side_effect=lambda _: self.event("task_started", "b"),
            ),
        ):
            cmd.return_value.returncode = 0
            self.assertEqual(watch.check(self.cfg, self.root), "started")
            self.assertEqual(cmd.call_args.args[0][1:4], ["queue", "--thread", "work"])
            self.assertIn("~/.agent-watchdog/work/TASK.md", cmd.call_args.args[0][-2])

    def test_ambiguous_delivery(self):
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(watch.subprocess, "run") as cmd,
            patch.object(watch.time, "sleep"),
        ):
            cmd.return_value.returncode = 0
            self.assertEqual(watch.check(self.cfg, self.root), "queued-unconfirmed")
            self.assertEqual(watch.check(self.cfg, self.root), "queue-unknown")
            cmd.assert_called_once()

    def test_setup(self):
        ids = [str(uuid.uuid4()) for _ in range(2)]
        folder = self.root / "sessions/2000/01/01"
        folder.mkdir(parents=True, exist_ok=True)
        for tid in ids:
            (folder / ("rollout-" + tid + ".jsonl")).write_text(
                self.judge.read_text().replace("judge", tid)
            )
        with (
            patch.dict(os.environ, HOME=str(self.root), CODEX_HOME=str(self.root)),
            patch.object(watch.shutil, "which", return_value="/bin/codex"),
            patch.object(
                watch.sys,
                "argv",
                ["watch", "init", ids[0], "--judge", ids[1], "--goal", "验收"],
            ),
        ):
            watch.main()
            with self.assertRaises(FileExistsError):
                watch.main()
            root = self.root / ".agent-watchdog" / ids[0]
            cfg = json.loads((root / "config.json").read_text())
            self.assertEqual(cfg["judge"], ids[1])
            self.assertEqual(watch.policy.limits(cfg), (1_000_000_000, 86400, 20))
            agent = plistlib.loads(
                plistlib.dumps(watch.agent(root, "demo", self.root, cfg))
            )
            self.assertEqual(agent["ProgramArguments"][-2:], ["run", ids[0]])
            self.assertFalse(agent["KeepAlive"]["SuccessfulExit"])

    def test_all_seven_combinations_through_batch_and_launch_agent(self):
        settings = {
            "rounds": (0, 0, 20),
            "tokens": (1000000000, 0, 0),
            "time": (0, 86400, 0),
            "rounds,time": (0, 86400, 20),
            "tokens,rounds": (1000000000, 0, 20),
            "time,tokens": (1000000000, 86400, 0),
            "rounds,time,tokens": (1000000000, 86400, 20),
        }
        for selection, expected in settings.items():
            with self.subTest(selection=selection):
                tid, root = self.cli_fixture({"limits": selection})
                cfg = watch.policy.load(root / "config.json")
                self.assertEqual(watch.policy.limits(cfg), expected)
                args = watch.agent(root, "test", self.root, cfg)["ProgramArguments"]
                self.assertEqual(args[-3], ":".join(map(str, expected)))
                if "tokens" in selection:
                    self.append_usage(Path(cfg["source"]), 5)
                active = watch.policy.activate(cfg, root)
                self.assertEqual(watch.policy.limits(active), expected)
                self.assertIsNone(watch.policy.budget(active, {}))
                self.assertEqual(watch.policy.activate(cfg, root), active)
                info = watch.policy.summary(root)
                self.assertCountEqual(info["enabled_limits"], selection.split(","))
                self.assertEqual(info["remaining_rounds"], expected[2] or None)
                watch.policy.thresholds(root, active)

    def test_invalid_combinations_and_disabled_overrides(self):
        for value in ("", "rounds,rounds", "tokens,", "invalid", "none"):
            with self.assertRaises(ValueError):
                watch.policy.parse_dimensions(value)
        for args in (["--limits", "tokens", "--max-nudges", "1"],
                     ["--limits", "time", "--max-tokens", "1"],
                     ["--limits", "rounds", "--max-seconds", "1"],
                     ["--limits", "time", "--budget-mode", "both"]):
            with self.assertRaises(SystemExit):
                watch.main(["init", str(uuid.uuid4()), *args])

    def test_no_implicit_twenty_attempt_limit(self):
        self.cfg.update(budget_mode="custom", limits=["time"], since=1)
        cfg = watch.policy.activate(self.cfg, self.root)
        watch.policy.save(self.root / "progress.json", {"count": 20})
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(watch.adapter, "deliver", return_value=0) as send,
            patch.object(watch.adapter, "started_after", return_value=True),
            patch.object(watch.time, "sleep"),
        ):
            self.assertEqual(watch.check(cfg, self.root), "started")
            send.assert_called_once()
        self.assertEqual(watch.policy.load(self.root / "progress.json")["count"], 21)

    def test_rounds_only_stops_retries_in_the_same_turn(self):
        self.cfg.update(budget_mode="custom", limits=["rounds"], max_nudges=1, since=1)
        cfg = watch.policy.activate(self.cfg, self.root)
        self.assertEqual(watch.policy.confirmation(cfg), "0:0:1")
        self.assertFalse(watch.policy.confirm(cfg, "0:86400:1"))
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(watch.adapter, "deliver", side_effect=FileNotFoundError) as send,
            patch.object(watch.time, "sleep"),
        ):
            self.assertEqual(watch.check(cfg, self.root), "limit-nudges")
            send.assert_called_once()

    def test_disabled_rounds_do_not_trigger_alerts(self):
        self.cfg.update(budget_mode="custom", limits=["time"], since=1)
        watch.policy.save(self.root / "config.json", self.cfg)
        cfg = watch.policy.activate(self.cfg, self.root)
        watch.policy.save(self.root / "progress.json", {"count": 50})
        watch.policy.thresholds(self.root, cfg)
        self.assertFalse((self.root / "warning.json").exists())

    def test_modes_and_confirmation(self):
        policy = watch.policy
        with (
            patch("builtins.print"),
            patch.object(watch.sys.stdin, "isatty", return_value=False),
        ):
            self.assertFalse(policy.confirm(self.cfg, None))
            self.assertFalse(policy.confirm(self.cfg, "100:20:3"))
            self.assertTrue(policy.confirm(self.cfg, "1000000000:86400:20"))
            self.cfg.update(budget_mode="time", max_seconds=60)
            self.assertEqual(policy.limits(self.cfg), (0, 60, 20))
            self.cfg.update(budget_mode="tokens", max_tokens=200)
            self.assertEqual(policy.limits(self.cfg), (200, 0, 20))
            with self.assertRaises(ValueError):
                policy.limits({**self.cfg, "max_tokens": 0})

    def test_prompt_requires_positive_response(self):
        with (
            patch("builtins.print"),
            patch.object(watch.sys.stdin, "isatty", return_value=True),
            patch("builtins.input", side_effect=["", "n", "确认"]),
        ):
            self.assertFalse(watch.policy.confirm(self.cfg, None))
            self.assertFalse(watch.policy.confirm(self.cfg, None))
            self.assertTrue(watch.policy.confirm(self.cfg, None))

    def test_budget_start_and_resume(self):
        self.cfg.update(budget_mode="both", since=1)
        self.event("token_count", info={"total_token_usage": {"total_tokens": 700}})
        with patch.object(watch.time, "time", return_value=100):
            watch.policy.activate(self.cfg, self.root, preview=True)
            self.assertFalse((self.root / "baseline.json").exists())
            first = watch.policy.activate(self.cfg, self.root)
        self.event("token_count", info={"total_token_usage": {"total_tokens": 800}})
        again = watch.policy.activate(self.cfg, self.root)
        self.assertEqual(first, again)
        self.assertEqual(again["started"], 100)
        self.assertEqual(again["baseline_tokens"], 700)
        with patch.object(watch.time, "time", return_value=86500):
            self.assertEqual(watch.policy.budget(again, {}), "limit-time")

    def test_time_only_without_usage(self):
        self.cfg.update(since=1, budget_mode="both")
        with self.assertRaises(ValueError):
            watch.policy.activate(self.cfg, self.root)
        self.cfg.update(budget_mode="time")
        cfg = watch.policy.activate(self.cfg, self.root)
        self.assertIsNone(watch.policy.budget(cfg, {}))

    def test_budget_during_decision(self):
        self.cfg.update(max_seconds=30, since=1)
        with (
            patch.object(watch.time, "time", side_effect=[2, 31]),
            patch.object(watch, "classify", return_value="GO"),
            patch.object(watch.subprocess, "run") as cmd,
        ):
            self.assertEqual(watch.check(self.cfg, self.root), "limit-time")
            cmd.assert_not_called()

    def test_migration(self):
        self.cfg.update(since=1, max_tokens=None, max_seconds=None)
        self.event("token_count", info={"total_token_usage": {"total_tokens": 700}})
        with patch.object(watch.time, "time", return_value=101):
            cfg = watch.policy.activate(self.cfg, self.root)
        self.assertEqual(cfg["started"], 101)
        self.assertEqual(cfg["max_seconds"], 86400)
        self.assertEqual(cfg["max_tokens"], 1000000000)

    def test_budget_limits(self):
        self.cfg.update(since=0, max_seconds=1)
        with patch.object(watch, "classify") as judge:
            self.assertEqual(watch.check(self.cfg, self.root), "limit-time")
            self.cfg.update(max_seconds=None, max_tokens=100, baseline_tokens=200)
            self.assertEqual(watch.check(self.cfg, self.root), "tokens-unknown")
            self.event("token_count", info={"total_token_usage": {"total_tokens": 300}})
            self.assertEqual(watch.check(self.cfg, self.root), "limit-tokens")
            judge.assert_not_called()

    def test_attempts_survive_restart(self):
        self.cfg.update(max_nudges=1)
        watch.policy.save(self.root / "progress.json", {"count": 1})
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(watch.subprocess, "run") as cmd,
        ):
            self.assertEqual(watch.check(self.cfg, self.root), "limit-nudges")
            cmd.assert_not_called()

    def test_cycle(self):
        report = watch.snapshot(self.path)[1]
        fp = watch.policy.fingerprint({**report, "proof": {}})
        watch.policy.save(self.root / "progress.json", {"recent": [fp, "other"]})
        with patch.object(watch, "classify") as judge:
            self.assertEqual(watch.check(self.cfg, self.root), "stalled")
            judge.assert_not_called()

    def test_evidence(self):
        report = self.root / "accept.json"
        self.cfg.update(report=str(report), require=["unit", "review"], since=0)
        with patch.object(watch, "classify", return_value="DONE"):
            for target, value in [
                ("work", "true"),
                ("wrong", True),
                ("work", False),
                ("work", True),
            ]:
                watch.policy.save(
                    report,
                    {"target": target, "checks": {"unit": True, "review": value}},
                )
                expected = (
                    "DONE"
                    if target == "work" and value is True
                    else "evidence-required"
                )
                self.assertEqual(watch.check(self.cfg, self.root), expected)

    def test_commit_gate(self):
        report = self.root / "report.json"
        self.cfg.update(
            report=str(report), require=["unit"], repo="repo", base="a", since=0
        )
        watch.policy.save(
            report, {"target": "work", "checks": {"unit": True}, "commit": "b"}
        )
        with (
            patch.object(watch.policy, "head", side_effect=["a", "c", "b", "b"]),
            patch.object(watch.subprocess, "run") as git,
        ):
            git.return_value.returncode = 0
            for expected in [False, False, True, False]:
                self.assertEqual(
                    watch.policy.accepted(watch.policy.evidence(self.cfg)), expected
                )
                if expected:
                    git.return_value.returncode = 1

    def test_cancel_does_not_require_acceptance(self):
        self.cfg.update(report=str(self.root / "absent"), require=["unit"], since=0)
        with patch.object(watch, "classify", return_value="CANCEL"):
            self.assertEqual(watch.check(self.cfg, self.root), "CANCEL")

    def test_alert_dedup(self):
        with (
            patch.object(watch.subprocess, "run") as cmd,
            patch.object(watch.sys, "platform", "darwin"),
        ):
            for status in ["WAIT", "WAIT", "started", "WAIT"]:
                watch.policy.record(self.root, {"notify": True}, status)
            self.assertEqual(cmd.call_count, 2)
            self.assertEqual(
                len((self.root / "alerts.jsonl").read_text().splitlines()), 2
            )

    def test_multi_target_list(self):
        for name, ident in [(".codex-thread-watch", "old"), (".agent-watchdog", "new")]:
            root = self.root / name / ident
            root.mkdir(parents=True)
            watch.policy.save(root / "config.json", {"judge": "shared"})
            self.assertEqual(watch.policy.directory(ident), root)
        with patch("builtins.print") as out:
            watch.policy.overview()
            self.assertEqual(
                {json.loads(call.args[0])["target"] for call in out.call_args_list},
                {"old", "new"},
            )

    def test_pause_from_steering_and_resume(self):
        with self.path.open("a") as out:
            print(
                json.dumps(
                    {
                        "type": "response_item",
                        "payload": {
                            "type": "function_call_output",
                            "name": "send_message_to_thread",
                            "output": "<codex_delegation><input>暂停，等我通知</input></codex_delegation>",
                        },
                    }
                ),
                file=out,
            )
        self.event("task_complete", "b", last_agent_message="阶段结束")
        with patch.object(watch, "classify", return_value="GO") as judge:
            for _ in range(2):
                self.assertEqual(watch.check(self.cfg, self.root), "paused")
            judge.assert_not_called()
            self.assertTrue((self.root / "pause").exists())

    def test_wait_not_rejudged(self):
        with patch.object(watch, "classify", side_effect=["WAIT", "GO"]) as judge:
            for _ in range(2):
                self.assertEqual(watch.check(self.cfg, self.root), "WAIT")
            judge.assert_called_once()

    def test_changed_proof_same_summary(self):
        report = self.root / "accept.json"
        self.cfg.update(report=str(report), require=["unit"], since=0)
        with patch.object(watch, "classify", return_value="DONE"):
            self.assertEqual(watch.check(self.cfg, self.root), "evidence-required")
            self.event("task_complete", "b", last_agent_message="还剩一项")
            watch.policy.save(report, {"target": "work", "checks": {"unit": True}})
            self.assertEqual(watch.check(self.cfg, self.root), "DONE")

    def test_bad_cli(self):
        with patch("sys.stderr"):
            for option in [
                ["--notify"],
                ["--interval", "1"],
                ["--report", "missing", "--require", "unit"],
            ]:
                with self.assertRaises(SystemExit):
                    watch.main(["run", str(uuid.uuid4()), *option])

    def test_invalid_latest_token_event(self):
        self.event("token_count", info={"total_token_usage": {"total_tokens": 500}})
        self.event("token_count", info=None)
        self.assertIsNone(watch.policy.tokens(self.path))

    @staticmethod
    def append_usage(path, total):
        payload = {
            "type": "token_count",
            "info": {"total_token_usage": {"total_tokens": total}},
        }
        with path.open("a") as stream:
            print(json.dumps({"type": "event_msg", "payload": payload}), file=stream)

    def usage_fixture(self):
        tid, root = self.cli_fixture()
        cfg = watch.policy.load(root / "config.json")
        cfg.update(budget_mode="both", max_tokens=100)
        watch.policy.save(root / "config.json", cfg)
        worker = Path(cfg["source"])
        judge = watch.locate(Path(cfg["home"]), cfg["judge"])
        self.append_usage(worker, 1000)
        self.append_usage(judge, 100)
        home = patch.dict(os.environ, CODEX_HOME=cfg["home"])
        home.start()
        self.addCleanup(home.stop)
        return tid, root, watch.policy.activate(cfg, root), worker, judge

    def pending_usage(self):
        fixture = self.usage_fixture()
        _, root, cfg, _, _ = fixture

        def fake(args, **kwargs):
            Path(args[6]).write_text("GO")

        with (
            patch.object(watch.subprocess, "run", side_effect=fake),
            patch.object(watch.time, "sleep"),
            patch.object(watch.adapter, "deliver") as send,
        ):
            self.assertEqual(watch.check(cfg, root), "judge-usage-unknown")
            send.assert_not_called()
        return fixture

    def test_late_judge_usage_resume_once(self):
        tid, root, cfg, worker, judge = self.pending_usage()
        self.append_usage(judge, 110)
        self.append_usage(worker, 1020)
        before = (root / "progress.json").read_bytes()
        for _ in range(2):
            self.assertEqual(watch.policy.summary(root)["remaining_tokens"], 70)
        self.assertEqual((root / "progress.json").read_bytes(), before)
        watch.main(["resume", tid, "--confirm-budget", "100:86400:20"])
        with patch.object(watch, "classify", return_value="WAIT") as classify:
            self.assertEqual(watch.check(cfg, root), "WAIT")
            classify.assert_called_once()
            self.assertEqual(watch.check(cfg, root), "WAIT")
        saved = watch.policy.load(root / "progress.json")
        self.assertEqual(saved["judge_tokens"], 10)
        self.assertNotIn("judge_checkpoint", saved)
        self.assertNotIn("judge_unknown", saved)

    def test_judge_partial_line_and_multiple_counts(self):
        _, root, cfg, _, judge = self.usage_fixture()
        event = {"type": "token_count", "info": {"total_token_usage": {"total_tokens": 104}}}
        line = json.dumps({"type": "event_msg", "payload": event})

        def partial(args, **kwargs):
            Path(args[6]).write_text("GO")
            with judge.open("a") as stream:
                stream.write(line[:12])

        with patch.object(watch.subprocess, "run", side_effect=partial):
            self.assertEqual(watch.check(cfg, root), "judge-usage-unknown")
        self.assertTrue(watch.policy.summary(root)["judge_unknown"])
        with judge.open("a") as stream:
            print(line[12:], file=stream)
        self.append_usage(judge, 112)
        with judge.open("a") as stream:
            print('{"type":"event_msg","payload":{"type":"task_started"}}', file=stream)
        self.append_usage(judge, 150)
        self.assertEqual(watch.policy.summary(root)["judge_tokens"], 12)

    def test_judge_file_replacement_blocks_recovery(self):
        _, root, cfg, _, judge = self.pending_usage()
        judge.rename(judge.with_suffix(".old"))
        self.append_usage(judge, 120)
        self.assertEqual(watch.check(cfg, root), "judge-usage-unknown")

    def test_late_judge_usage_hits_limit_before_classification(self):
        _, root, cfg, _, judge = self.pending_usage()
        self.append_usage(judge, 200)
        with patch.object(watch, "classify") as classify:
            self.assertEqual(watch.check(cfg, root), "limit-tokens")
            classify.assert_not_called()
        self.assertEqual(watch.policy.summary(root)["remaining_tokens"], 0)

    def test_no_credit_for_new_judge_turn_or_legacy_unknown(self):
        _, root, cfg, _, judge = self.pending_usage()
        with judge.open("a") as stream:
            event = {"type": "event_msg", "payload": {"type": "task_started"}}
            print(json.dumps(event), file=stream)
        self.append_usage(judge, 150)
        self.assertEqual(watch.check(cfg, root), "judge-usage-unknown")
        watch.policy.save(root / "progress.json", {"judge_unknown": True})
        self.assertEqual(watch.check(cfg, root), "judge-usage-unknown")
        self.assertIsNone(watch.policy.summary(root)["remaining_tokens"])

    def test_paused_live_usage_and_exhausted_resume(self):
        tid, root, cfg, worker, _ = self.usage_fixture()
        watch.policy.save(root / "progress.json", {"tokens": 0, "judge_tokens": 5})
        watch.main(["pause", tid])
        self.append_usage(worker, 1040)
        self.assertEqual(watch.policy.summary(root)["remaining_tokens"], 55)
        self.append_usage(worker, 1120)
        self.assertEqual(watch.check(cfg, root), "paused")
        info = watch.policy.summary(root)
        self.assertEqual((info["target_tokens"], info["remaining_tokens"]), (120, 0))
        with (
            patch.object(watch.policy, "confirm") as confirm,
            self.assertRaises(SystemExit),
        ):
            watch.main(["resume", tid, "--confirm-budget", "100:86400:20"])
        confirm.assert_not_called()
        self.assertEqual(watch.sup.control(root), "paused")

    def test_missing_or_regressing_worker_usage_is_not_a_balance(self):
        _, root, cfg, worker, _ = self.usage_fixture()
        watch.policy.save(root / "progress.json", {"tokens": 20})
        self.append_usage(worker, 1010)
        for _ in range(2):
            info = watch.policy.summary(root)
            self.assertTrue(info["target_unknown"])
            self.assertIsNone(info["target_tokens"])
            self.assertIsNone(info["remaining_tokens"])
            self.assertEqual(watch.check(cfg, root), "tokens-unknown")
            worker.unlink(missing_ok=True)

    def test_judge_budget(self):
        self.cfg.update(max_tokens=100, baseline_tokens=50)
        self.event("token_count", info={"total_token_usage": {"total_tokens": 140}})

        def judge(cfg, sample):
            sample["judge_delta"] = 10
            return "GO"

        with (
            patch.object(watch, "classify", side_effect=judge),
            patch.object(watch.adapter, "deliver") as send,
        ):
            self.assertEqual(watch.check(self.cfg, self.root), "limit-tokens")
            send.assert_not_called()

    def test_retry_only_before_spawn(self):
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(
                watch.adapter,
                "deliver",
                side_effect=[FileNotFoundError(), PermissionError(), 1],
            ) as send,
            patch.object(watch.time, "sleep"),
        ):
            self.assertEqual(watch.check(self.cfg, self.root), "queue-unknown")
            self.assertEqual(watch.check(self.cfg, self.root), "queue-unknown")
            self.assertEqual(send.call_count, 3)
            self.assertEqual(watch.policy.load(self.root / "progress.json")["count"], 3)

    def test_failed_spawn_exhausted(self):
        with (
            patch.object(watch, "classify", return_value="GO"),
            patch.object(
                watch.adapter, "deliver", side_effect=FileNotFoundError()
            ) as send,
            patch.object(watch.time, "sleep"),
        ):
            self.assertEqual(watch.check(self.cfg, self.root), "queue-error-review")
            self.assertEqual(send.call_count, 3)
            self.assertEqual(
                watch.policy.load(self.root / "progress.json")["delivery"], "FAILED"
            )

    def test_block_unsafe_judge(self):
        self.judge.write_text(
            self.judge.read_text().replace("read-only", "danger-full-access")
        )
        with patch.object(watch.subprocess, "run") as cmd:
            self.assertEqual(watch.check(self.cfg, self.root), "judge-unsafe")
            cmd.assert_not_called()

    def test_lock_timeout(self):
        with (
            (self.root / "lock").open("a") as lock,
            (self.root / "lock").open("a") as other,
        ):
            watch.adapter.acquire(lock, 0)
            with self.assertRaises(TimeoutError):
                watch.adapter.acquire(other, 0)

    def test_thresholds(self):
        self.cfg.update(since=1, budget_mode="time")
        watch.policy.save(self.root / "config.json", self.cfg)
        cfg = watch.policy.activate(self.cfg, self.root)
        for count in (10, 10, 16, 19, 20):
            watch.policy.save(self.root / "progress.json", {"count": count})
            watch.policy.thresholds(self.root, cfg)
        self.assertEqual(
            [
                json.loads(l)["status"]
                for l in (self.root / "alerts.jsonl").read_text().splitlines()
            ],
            ["budget-50%", "budget-80%", "budget-95%"],
        )

    def board_event(self, kind, payload):
        with self.path.open("a") as stream:
            print(json.dumps({"type": kind, "payload": payload}), file=stream)

    def test_board_created_per_worker_and_archived(self):
        tid, root = self.cli_fixture()
        page = root / "TASK.md"
        self.assertIn("finish", page.read_text())
        self.assertEqual(page.stat().st_mode & 0o077, 0)
        self.assertEqual(watch.policy.summary(root)["board_path"], str(page))
        _, other = self.cli_fixture()
        self.assertNotIn(tid, (other / "TASK.md").read_text())
        with patch.dict(os.environ, CODEX_HOME=str(self.root / ".codex")):
            watch.main(["pause", tid])
            self.assertIn("**paused**", page.read_text())
            watch.main(["resume", tid, "--confirm-budget", "0:86400:20"])
            self.assertNotIn("**paused**", page.read_text())
            watch.main(["stop", tid])
            self.assertIn("**stopped**", page.read_text())
            watch.main(["reset", tid])
        self.assertTrue(list((root.parent / "archive").glob("*/TASK.md")))

    def test_board_tracks_live_plan_and_handoff(self):
        self.cfg.update(budget_mode="time", since=1, interval=600)
        watch.policy.save(self.root / "config.json", self.cfg)
        page = self.root / "TASK.md"
        self.event("task_started", "b")
        plan = [{"step": "Build", "status": "completed"},
                {"step": "Test", "status": "in_progress"}]
        screens = []

        def advance(_):
            screens.append(page.read_text())
            if len(screens) == 1:
                with page.open("a") as f:
                    print("Preserve my decision", file=f)
                self.board_event("response_item", {
                    "type": "function_call", "name": "update_plan",
                    "arguments": json.dumps({"plan": plan}),
                })
                self.event("agent_message", "b", message="Testing branch")
            elif len(screens) == 2:
                self.event("agent_message", "b", message="Suite passed")
            else:
                self.event("task_complete", "b", last_agent_message="All verified")
                if len(screens) > 4:
                    self.fail("Watcher did not close")

        with (
            patch.object(watch.time, "sleep", side_effect=advance),
            patch.object(watch, "classify", return_value="DONE"),
            patch.object(watch.adapter, "deliver") as deliver,
        ):
            watch.monitor(self.cfg, self.root)
        deliver.assert_not_called()
        self.assertIn("1/2", screens[1])
        self.assertIn("[x] Build", screens[1])
        self.assertIn("Testing branch", screens[1])
        self.assertIn("Suite passed", screens[2])
        self.assertIn("**验收通过**", page.read_text())
        self.assertIn("All verified", page.read_text())
        self.assertIn("Preserve my decision", page.read_text())
        self.assertNotIn("还剩一项", page.read_text())

    def test_board_partial_resume_and_excluded_inputs(self):
        sync = watch.task_board.sync
        page = self.root / "TASK.md"
        sync(self.root, self.cfg)
        self.board_event("response_item", {"role": "user", "content": [{"text": "private user"}]})
        self.board_event("response_item", {"type": "function_call_output", "output": "private tool"})
        self.event("agent_message", message="Progress password=secretvalue")
        with self.path.open("a") as f:
            f.write('{"type":"event_msg","payload":{"type":"agent_message",')
        sync(self.root, self.cfg)
        self.assertNotIn("secretvalue", page.read_text())
        self.assertNotIn("private", page.read_text())
        with self.path.open("a") as f:
            f.write('"message":"New milestone"}}\n')
        for _ in range(2):
            sync(self.root, self.cfg)
        self.assertEqual(page.read_text().count("New milestone"), 1)

    def test_board_does_not_overwrite_unrecognized_file(self):
        page = self.root / "TASK.md"
        page.write_text("Independent notes")
        watch.task_board.sync(self.root, self.cfg)
        self.assertEqual(page.read_text(), "Independent notes")
        page.unlink()
        page.symlink_to(self.path)
        before = self.path.read_bytes()
        watch.task_board.sync(self.root, self.cfg)
        self.assertEqual(self.path.read_bytes(), before)

    def test_board_is_bundled_with_installed_service(self):
        tid, root = self.cli_fixture()
        with (
            patch.dict(os.environ, CODEX_HOME=str(self.root / ".codex")),
            patch.object(watch.sys, "platform", "darwin"),
            patch.object(watch.subprocess, "run"),
        ):
            watch.main(["install", tid, "--confirm-budget", "0:86400:20"])
        self.assertEqual((root / "task_board.py").read_bytes(),
                         Path(watch.task_board.__file__).read_bytes())

    def test_board_keeps_latest_updates_and_excludes_reasoning(self):
        for n in range(10):
            self.event("agent_message", message=f"Progress item {n}")
        self.board_event("response_item", {
            "type": "message", "role": "assistant", "phase": "analysis",
            "content": [{"type": "output_text", "text": "private text"}],
        })
        watch.task_board.sync(self.root, self.cfg)
        page = (self.root / "TASK.md").read_text()
        self.assertNotIn("private text", page)
        self.assertNotIn("Progress item 1", page)
        self.assertEqual(page.count("Progress item"), 3)
        self.assertLess(page.index("Progress item 9"), page.index("Progress item 7"))

    def test_each_turn_rereads_free_form_notes_even_if_summary_repeats(self):
        page = self.root / "TASK.md"
        sync = watch.task_board.sync
        sync(self.root, self.cfg)
        self.assertNotIn("## 计划", page.read_text())
        self.assertNotIn("阻塞与待决事项", page.read_text())
        for turn, note in (("second", "## Draft\nA paragraph."), ("third", "| A | B |\n| - | - |\n| 1 | 2 |")):
            top = page.read_text().partition(watch.task_board.MARK)[0]
            page.write_text(top + watch.task_board.MARK + "\n" + note)
            self.event("task_started", turn)
            sync(self.root, self.cfg)
            self.assertIn(turn + " task_started", page.read_text())
            self.assertTrue(page.read_text().endswith(note))
            self.event("task_complete", turn, last_agent_message="same result")
            sync(self.root, self.cfg)
            self.assertIn(turn + " task_complete", page.read_text())
            self.assertTrue(page.read_text().endswith(note))

    def test_idle_board_edit_is_compacted_without_an_extra_decision(self):
        self.cfg.update(budget_mode="time", since=1, interval=600)
        watch.policy.save(self.root / "config.json", self.cfg)
        page = self.root / "TASK.md"
        ticks = []

        def edit(_):
            ticks.append(True)
            if len(ticks) == 2:
                with page.open("a") as stream:
                    stream.write("note\n" * 1001)
            if len(ticks) == 3:
                self.assertLessEqual(len(page.read_text().splitlines()), 1000)
                self.assertIn("TASK-history-", page.read_text())
                (self.root / "stop").touch()

        with (
            patch.object(watch.time, "sleep", side_effect=edit),
            patch.object(watch, "classify", return_value="WAIT") as judge,
            patch.object(watch.adapter, "deliver") as send,
        ):
            watch.monitor(self.cfg, self.root)
        judge.assert_called_once()
        send.assert_not_called()

    def test_board_limit_includes_generated_section_and_preserves_exact_original(self):
        page = self.root / "TASK.md"
        sync = watch.task_board.sync
        sync(self.root, self.cfg)
        top = page.read_text().partition(watch.task_board.MARK)[0] + watch.task_board.MARK
        human = "\n## 人工备注\nDo not lose this decision.\n"
        exact = top + "\n" + "step\n" * (1000 - len((top + "\n" + human).splitlines())) + human
        self.assertEqual(len(exact.splitlines()), 1000)
        page.write_text(exact)
        sync(self.root, self.cfg)
        self.assertEqual(page.read_text(), exact)
        self.assertFalse(list(self.root.glob("TASK-history-*.md")))
        original = exact.replace("## 人工备注", "last step\n## 人工备注").encode()
        page.write_bytes(original)
        sync(self.root, self.cfg)
        archive, = self.root.glob("TASK-history-*.md")
        self.assertEqual(archive.read_bytes(), original)
        self.assertEqual(archive.stat().st_mode & 0o077, 0)
        self.assertIn(archive.name, page.read_text())
        self.assertIn("last step", page.read_text())
        self.assertTrue(page.read_text().endswith(human[1:]))
        self.assertLessEqual(len(page.read_text().splitlines()), 1000)
        self.event("task_started", "later")
        sync(self.root, self.cfg)
        self.assertIn(archive.name, page.read_text())
        self.assertEqual(len(list(self.root.glob("TASK-history-*.md"))), 1)

    def test_board_oversized_human_notes_and_failed_archive(self):
        page = self.root / "TASK.md"
        sync = watch.task_board.sync
        sync(self.root, self.cfg)
        with page.open("a") as stream:
            stream.write("human decision\n" * 1300 + "latest note\n")
        original = page.read_bytes()
        with patch.object(watch.task_board.tempfile, "NamedTemporaryFile", side_effect=OSError):
            sync(self.root, self.cfg)
        self.assertEqual(page.read_bytes(), original)
        sync(self.root, self.cfg)
        self.assertLessEqual(len(page.read_text().splitlines()), 1000)
        self.assertIn("latest note", page.read_text())
        self.assertEqual(next(self.root.glob("TASK-history-*.md")).read_bytes(), original)

    def test_board_reminder_filtered_from_user_history(self):
        msg = watch.adapter.reminder("work", ".agent-watchdog")
        self.assertIn("~/.agent-watchdog/work/TASK.md", msg)
        self.assertIn("1000", msg)
        old = watch.adapter.REMINDER + "\n" + watch.adapter.OLD_HANDOFF.format(
            path="~/.agent-watchdog/work/TASK.md"
        )
        for value in ("User goal", watch.adapter.REMINDER, old, msg):
            self.board_event("response_item", {"role": "user", "content": [{"text": value}]})
        self.event("task_complete", "b", last_agent_message="Phase 1")
        self.assertEqual(watch.snapshot(self.path)[1]["users"], ["User goal"])
        self.assertFalse(watch.adapter.is_reminder(msg + " Stop now"))

    def test_monitor_partial_start_and_stop(self):
        self.cfg.update(budget_mode="time", since=1, interval=600)
        watch.policy.save(self.root / "config.json", self.cfg)
        with self.path.open("ab") as f:
            f.write(b'{"type":"event_msg","pay')
        events = []

        def advance(_):
            events.append(watch.policy.load(self.root / "status.json")["status"])
            if len(events) == 1:
                with self.path.open("ab") as f:
                    f.write(
                        b'load":{"type":"task_complete","turn_id":"b","last_agent_message":"finish"}}\n'
                    )
            else:
                (self.root / "stop").touch()

        with (
            patch.object(watch.time, "sleep", side_effect=advance),
            patch.object(watch, "classify", return_value="WAIT"),
        ):
            watch.monitor(self.cfg, self.root)
        self.assertEqual(events, ["partial", "WAIT"])
        self.assertFalse(watch.policy.running(self.root))

    def cli_fixture(self, budget=None):
        tid = str(uuid.uuid4())
        judge = str(uuid.uuid4())
        home = self.root / ".codex"
        folder = home / "sessions/2000/01/01"
        folder.mkdir(parents=True, exist_ok=True)
        for key in (tid, judge):
            (folder / f"rollout-{key}.jsonl").write_text(
                self.judge.read_text().replace("judge", key)
            )
        manifest = self.root / "manifest.json"
        watch.policy.save(
            manifest,
            [{"target": tid, "judge": judge, "goal": "finish", **(budget or {"budget_mode": "time"})}],
        )
        with (
            patch.object(watch.shutil, "which", return_value="/bin/codex"),
            patch.dict(os.environ, CODEX_HOME=str(home)),
        ):
            watch.main(["batch", str(manifest)])
        return tid, watch.policy.directory(tid)

    def test_bootstrap_failure_no_baseline(self):
        tid, root = self.cli_fixture()
        with (
            patch.dict(os.environ, CODEX_HOME=str(self.root / ".codex")),
            patch.object(watch.sys, "platform", "darwin"),
            patch.object(
                watch.subprocess,
                "run",
                side_effect=watch.subprocess.CalledProcessError(1, "launchctl"),
            ),
            self.assertRaises(watch.subprocess.CalledProcessError),
        ):
            watch.main(["install", tid, "--confirm-budget", "0:86400:20"])
        self.assertFalse((root / "baseline.json").exists())

    def test_control_cli(self):
        tid, root = self.cli_fixture()
        with patch.dict(os.environ, CODEX_HOME=str(self.root / ".codex")):
            watch.main(["pause", tid])
            self.assertEqual(watch.sup.control(root), "paused")
            watch.main(["resume", tid, "--confirm-budget", "0:86400:20"])
            self.assertIsNone(watch.sup.control(root))
            watch.main(["stop", tid])
            self.assertEqual(watch.sup.control(root), "stopped")
            watch.main(["reset", tid])
            self.assertFalse(root.exists())
            self.assertTrue(list((root.parent / "archive").glob("*/config.json")))

    def test_recovery_preserves_budget(self):
        tid, root = self.cli_fixture()
        cfg = watch.policy.load(root / "config.json")
        _, data = watch.snapshot(Path(cfg["source"]))
        watch.policy.save(
            root / "progress.json",
            {"turn": data["turn"], "count": 2, "delivery": "UNKNOWN"},
        )
        with patch.dict(os.environ, CODEX_HOME=str(self.root / ".codex")):
            watch.main(
                [
                    "retry",
                    tid,
                    "--verified-undelivered",
                    "--confirm-budget",
                    "0:86400:20",
                ]
            )
        saved = watch.policy.load(root / "progress.json")
        self.assertEqual(saved["count"], 2)
        self.assertNotIn("turn", saved)
        self.assertEqual(saved["delivery"], "RETRY_APPROVED")

    def test_approval_and_fingerprint(self):
        _, root = self.cli_fixture()
        cfg = watch.policy.load(root / "config.json")
        args = watch.agent(root, "label", self.root, cfg)["ProgramArguments"][2:]
        cfg["goal"] = "different goal"
        watch.policy.save(root / "config.json", cfg)
        with (
            patch.dict(os.environ, CODEX_HOME=str(self.root / ".codex")),
            patch.object(watch, "monitor") as mon,
        ):
            watch.main(args)
            mon.assert_not_called()
        self.assertEqual(
            watch.policy.load(root / "status.json")["status"], "configuration-changed"
        )


if __name__ == "__main__":
    unittest.main()
