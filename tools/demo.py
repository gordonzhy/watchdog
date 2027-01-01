"""Exercise the real decision and delivery state machines with synthetic events."""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/agent-watchdog/scripts")
)
import watch


def demo(root):
    source = root / "worker.jsonl"
    report = root / "proof.json"
    cfg = {
        "target": "demo",
        "goal": "Pass both checks",
        "source": str(source),
        "report": str(report),
        "require": ["unit", "review"],
        "since": 0,
        "max_nudges": 2,
    }

    def event(kind, turn, summary=""):
        payload = {"type": kind, "turn_id": turn, "last_agent_message": summary}
        with source.open("a") as stream:
            print(json.dumps({"type": "event_msg", "payload": payload}), file=stream)

    def step(label, expected):
        result = watch.check(cfg, root)
        print(f"{label:<43} {result}")
        if result != expected:
            raise RuntimeError(f"Expected {expected}, got {result}")

    with (
        patch.object(watch, "classify", side_effect=["GO", "DONE", "DONE"]),
        patch.object(watch.adapter, "deliver", return_value=0) as queue,
        patch.object(
            watch.time, "sleep", side_effect=lambda _: event("task_started", "2")
        ),
    ):
        event("task_started", "1")
        step("Worker is running", "task_started")
        event("task_complete", "1", "Unit tests passed. Review pending.")
        step("Work remains. Simulate one reminder", "started")
        event("task_complete", "2", "All checks passed.")
        step("Judge says done. Report is missing", "evidence-required")
        report.write_text(
            json.dumps({"target": "demo", "checks": {"unit": True, "review": True}})
        )
        step("Report arrives. Both checks pass", "DONE")
        queue.assert_called_once()
        print("1 simulated reminder | 0 live Codex calls")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        demo(Path(directory))
