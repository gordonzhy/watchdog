---
name: agent-watchdog
description: Supervise local Codex threads, check evidence and remind idle workers to continue within confirmed budgets. Use for ongoing monitoring, pauses, delivery diagnosis and stopping an existing watch.
---

# Watchdog

For a one-time progress question, inspect the thread and answer. Start supervision only when the user authorizes ongoing reminders. For an existing watch, handle pause and stop requests immediately. Run commands below from this skill directory.

## Prepare

1. Check `python3 -B scripts/watch.py list` and any manually installed watchers. One worker may have only one supervisor. Resolve the exact thread, latest user scope, completion criteria and prohibited actions through available history tools. If the ID or goal is ambiguous, clarify it.
2. Read the [operator guide](references/operations.md) before first use. Verify the local daemon, unarchived JSONL history and a separate idle, read-only judge. Do not use the worker or coordinating thread as judge. Create a dedicated judge only with permission. Use separate judges across data boundaries. Never silently fall back to a privileged thread.
3. Explain that the judge will retain the goal, recent messages, summaries and check results. Do not process confidential transcripts outside their approved scope. Logged permissions are only a preflight check. Disable unnecessary integrations.
4. Configure each worker with an explicit goal. Confirm the target and actual limits before starting, installing, manually restarting, resuming or retrying. A user who already explicitly approved the exact limits for this request need not repeat them. Silence, a generic “continue” or an unsubmitted default is insufficient. Changes require renewed consent.

> For this worker, the defaults are 1 billion combined worker and judge tokens, 24 elapsed hours and 20 reminder attempts. Reaching a limit prevents further reminders. Active work may continue. Do you approve these limits or want smaller ones?

Use the actual configured amounts in that prompt. For multiple workers show each budget. In an interactive terminal use the script prompt. In a noninteractive session pass `--confirm-budget TOKENS:SECONDS:ATTEMPTS` only after explicit confirmation. Use 0 for disabled dimensions. Automatic recovery with the same configuration does not require a new prompt. Neither a CLI argument nor a local audit record proves human identity.

## Operate

```sh
W=scripts/watch.py
python3 -B "$W" init "$TARGET" --judge "$JUDGE" --goal "$GOAL" --interval 600
python3 -B "$W" preview "$TARGET"
```

Preview never queues a reminder. It may spend tokens outside the supervised budget. For approved work use `run "$TARGET"` in the foreground or `install "$TARGET"` for a macOS LaunchAgent. Check status and heartbeat. Keep the host awake, logged in and able to read its session files.

- GO allows one fixed reminder after evidence, budget and state rechecks. Never forward arbitrary judge text.
- WAIT and STALLED hold the current sample. PAUSE persists until authorized resume. Respect user cancellation and new instructions.
- DONE requires the configured evidence. CANCEL ends supervision without acceptance.
- A queued reminder may fail to wake a worker. Confirm a new turn and inspect actual work before reporting success. If delivery is uncertain, do not resend without verification.

Use `status` or `report` to inspect the task. Use `pause`, `resume` and `stop` with the worker UUID. Stop does not interrupt the worker or recall messages. Report remaining work, budget use, delivery confidence and how to stop. Keep real IDs, session logs, credentials and private configuration out of shared files.
