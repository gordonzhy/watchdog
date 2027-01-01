# Watchdog

Watchdog is a Codex skill that checks progress against your acceptance criteria and reminds an idle agent to continue when authorized work remains. Limit tokens, elapsed time or both, with a separate reminder cap per worker.

[简体中文](README.zh-CN.md) · [Prompt-only skill](skills/agent-watchdog/SKILL.md) · [Security](SECURITY.md) · [MIT](LICENSE)

## Install Watchdog

Open Codex in your project and send this message.

```text
Install the prompt-only Watchdog skill from https://github.com/gordonzhy/watchdog in this project. Copy only SKILL.md and LICENSE from skills/agent-watchdog/ into .agents/skills/agent-watchdog/. Do not run repository scripts or overwrite an existing skill. Verify the files and tell me how to invoke it.
```

## Where should I run Watchdog?

| Your situation | Where to send the request | Who does the work |
| --- | --- | --- |
| An existing thread keeps stopping before it finishes | **Open one supervisor thread B** and give it the ID of the original thread A | A continues with its original context |
| You already delegated work to a subagent | Name the existing subagent in its parent thread | The selected subagent |
| You want the current thread to finish several milestones | Ask in the current thread | The thread checks its own progress while active. It cannot wake itself after it exits. |

The prompt edition needs no Python. The supervisor must stay active and be able to read the worker, wait and send messages. Some hosts can only contact their own subagents. An ID alone cannot grant access to another thread. For supervision after the chat ends, see the background option below.

### Watch an existing thread from a new one (recommended)

1. Get the ID of the original thread A and keep it open. If needed, ask A for its current thread ID.
2. Open B once in the same project. Replace <A_ID> and the goal below, then send this to B.

```text
Use $agent-watchdog to check thread <A_ID> every 10 minutes. The goal is to fix the failing tests and provide a passing full regression report. Leave it alone while active. When idle with authorized work left, remind it in the original thread. Use both limits with 2 million tokens, 1 hour and 3 reminder attempts. Verify access, usage tracking, waiting and messaging. Show me the target and limits and wait for approval before starting.
```

3. Approve the budget in B. Ask B for progress, pause or stop requests. Review the deliverables in A. After sending a reminder, B should verify that A actually started another turn. Supervision ends when the acceptance criteria are met.

### Watch an existing subagent from its parent

Send this in the parent thread. Replace “Tester” with the actual name or ID. No extra supervisor thread is needed.

```text
Use $agent-watchdog to check the existing subagent “Tester” every 10 minutes until it delivers a list of failing tests with reproduction steps. Use time mode for 30 minutes with at most 2 reminder attempts. Confirm the target and budget with me first. Do not create a new subagent.
```

If the current thread owns the entire task, ask it to “Use $agent-watchdog to check the acceptance list after each milestone and continue the remaining authorized work.” This only provides in-session progress checks.

## Three budget modes

Choose a mode per worker. These defaults can be lowered before starting.

| Mode | Token limit | Elapsed time | When to choose it |
| --- | ---: | ---: | --- |
| Both `both` (default) | 1 billion | 24 hours | Control both usage and duration. The first limit reached stops reminders. |
| Tokens only `tokens` | 1 billion | Off | Usage is measurable and duration is hard to predict. |
| Time only `time` | Off | 24 hours | You have a deadline or lack reliable token counts. |

**All three modes also cap reminder attempts at 20 per worker by default.** Confirm the actual limits before starting or resuming. In the first example, the third attempt exhausts the reminder budget even if only 15 minutes and 100,000 tokens have elapsed. A limit prevents new reminders. Active work can still consume tokens, so this cannot cap your bill.

- **Prompt edition** relies on host counters. If token usage is unavailable, you can explicitly approve time mode. If the selected limits cannot be enforced, only a one-time assessment is available.
- **Background runtime** counts the worker’s token increase plus observed judge usage from the first authorized start. Pauses, sleep and downtime count toward elapsed time. Restarts preserve usage. The highest usage ratio drives warnings at 50%, 80% and 95%. When crossing multiple thresholds at once, only the highest is recorded.

## Need it to keep watching after you leave?

Replace <ID> with the worker thread ID and send this to Codex.

```text
Set up the full Watchdog skill from https://github.com/gordonzhy/watchdog in this project. Preserve existing settings. Check background support and watch thread <ID> at each turn end with a ten-minute fallback. Show me the goal, read-only judge and maximum budgets for approval before starting. Handle setup yourself and verify that the watcher is running.
```

| Capability | Prompt only | Background runtime |
| --- | --- | --- |
| Work through milestones | Yes | Yes |
| Watch another thread | While the host provides tools and keeps the supervisor active | Local Codex |
| Continue watching after the supervisor chat exits | No | Yes, while the host stays awake |
| Budgets and duplicate prevention | Limited to what the host exposes | Persistent accounting, alerts and turn tracking |
| Requirements | An agent that reads instructions | Python 3.10+, local Codex CLI and compatible session history |

A local process schedules checks. A separate read-only judge assesses progress and retains recent messages and summaries. Reuse it within one trust boundary across checks. macOS supports a login LaunchAgent. On other POSIX systems keep the foreground process running.

## Everyday controls

- **Status** — “Show me the workers Watchdog is supervising and their remaining budgets.”
- **Pause** — “Pause this watch and keep its progress.”
- **Resume** — “Show remaining limits and wait for my approval before resuming.”
- **Stop** — “Stop supervision and verify that it stopped. Leave the worker alone.”
- **Remove** — “Stop this project's watches and remove Watchdog. Preserve my history and unrelated skills.”

[Background demo](docs/demo.gif) · [Operator guide](skills/agent-watchdog/references/operations.md) · [Architecture](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Release checklist](docs/releasing.md)
