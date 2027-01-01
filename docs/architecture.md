# How a reminder is delivered

The managing agent follows the [skill instructions](../skills/agent-watchdog/SKILL.md) to configure and control one local watcher per worker. The process owns the schedule, state and budgets. On macOS a registered LaunchAgent can continue after the management chat closes.

A worker runs the task. A dedicated judge sees a small sample of its history. A local process owns the decision to send a fixed reminder. Model text is never passed through as a shell command or a free-form instruction to the worker.

| Module | Responsibility |
| --- | --- |
| [task_board.py](../skills/agent-watchdog/scripts/task_board.py) | Local progress page and cross-turn handoff |
| [watch.py](../skills/agent-watchdog/scripts/watch.py) | CLI, worker lock, event loop, state changes and macOS service |
| [codex_adapter.py](../skills/agent-watchdog/scripts/codex_adapter.py) | Local history, turn boundaries, judge calls and delivery |
| [oversight.py](../skills/agent-watchdog/scripts/oversight.py) | Evidence, token accounting, heartbeat summaries, alerts and consent records |
| [supervision.py](../skills/agent-watchdog/scripts/supervision.py) | Stop and pause signals, durable delivery transitions, bounded retries |

## Task page

The watcher follows complete JSONL records using a separate cursor. It starts at the most recent turn in the last 16 MiB and reads at most that much per refresh. It accepts native update_plan steps and public assistant progress or final text. It skips user input, reasoning and tool results. Refreshes trigger no judge or queue calls.

Watchdog re-reads the page on worker events and local edits. It preserves the free-form suffix below the marker up to the 1000-line total. Before shortening an overflow it saves the full original in a private sibling file and links it from the page. It serializes refreshes, compares the original content before atomic replacement and defers updates on conflicts. Reload before editing. The page cannot change decisions, authorization or acceptance criteria.

## Decision cycle

1. Acquire one process lock per worker. Establish the budget baseline only after startup. Inspect the current state and scan new complete records every two seconds. Recheck periodically, every 600 seconds by default.
2. Respect control signals and budgets. Stop on explicit cancellation. Skip active, incomplete and interrupted turns. Recognize direct pause requests and forwarded instructions. Language interpretation is imperfect. Use the explicit pause command when certainty matters.
3. Read up to 16 MiB of recent local history. Compare the last two summaries, up to three recent instructions and configured Git or report evidence. Hold repeated samples. The judge lock serializes calls for a shared judge.
4. Accept a single decision word. WAIT and STALLED hold the sample. PAUSE persists. CANCEL closes without acceptance. DONE must pass the configured evidence gate. GO triggers fresh state and budget checks.
5. Record each delivery attempt before invoking the queue. Observe the worker for a new turn. Never interpret a successful queue command alone as proof of progress.

## Delivery outcomes

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> SENDING
    SENDING --> SENT: queue succeeded
    SENDING --> FAILED: executable unavailable
    FAILED --> SENDING: bounded retry
    SENDING --> UNKNOWN: ambiguous failure
    SENT --> STARTED: new turn observed
    SENT --> UNKNOWN: no start observed
    UNKNOWN --> RETRY_APPROVED: verified non-delivery and user approval
    RETRY_APPROVED --> PENDING: re-evaluation permits
```

Only a missing executable or denied execution causes automatic retries, with at most three attempts including the first one. A new worker turn might have another cause. Concurrent human messages, model calls and queued work cannot be made atomic through a local file watcher.

## Compatibility

The first public beta candidate targets the local Codex CLI 0.177.4 history layout. The runtime uses Python's standard library including POSIX file locking. Offline tests cover simulated histories, processes and delivery failures. They do not certify live permissions, provider behavior, exact token accounting or desktop notifications. Verify those on an authorized disposable task after a CLI update.
