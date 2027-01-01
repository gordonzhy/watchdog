# Watchdog

Watchdog is a Codex skill managed through natural language. The agent installs, configures and controls a local process that checks progress at turn boundaries and every 10 minutes by default. If an idle worker has authorized work left, the process reminds it to continue in the original thread.

Set **token limits, elapsed time limits or both**, plus a separate reminder cap for each worker.

[简体中文](README.zh-CN.md) · [Skill instructions](skills/agent-watchdog/SKILL.md) · [Security](SECURITY.md) · [MIT](LICENSE)

## Install Watchdog

Open Codex in the target project and send this request. The agent handles the commands.

```text
Install Watchdog from https://github.com/gordonzhy/watchdog in this project. Copy the entire skills/agent-watchdog/ directory into .agents/skills/agent-watchdog/. Preserve existing settings and local edits. Check and configure the environment, report readiness and leave supervision stopped.
```

Installation and activation are separate. For an older installation containing only SKILL.md and LICENSE, use the same request to add the runtime and update the instructions. Invoke `$agent-watchdog` in a new project conversation after installation.

## Supervision modes and thread roles

| Use case | Where to send the instruction | Task owner |
| --- | --- | --- |
| Cross-thread supervision (recommended) | New management thread B, specifying the ID of A | Original worker thread A with its existing context |
| Subagent supervision | Parent thread, specifying the existing subagent | A subagent with independent local history and support for resume by ID |

The management thread receives requests. The local process schedules checks, tracks budgets and delivers reminders. A dedicated read-only judge assesses progress using recent messages, summaries and acceptance evidence. The judge retains this information and can be reused across checks within the same trust boundary.

### Cross-thread supervision

1. Get the ID of worker thread A and open management thread B in the same project.
2. Replace `<A_ID>` and the goal in the example, then send the request to B.

```text
Use $agent-watchdog to supervise thread <A_ID> at turn boundaries and every 10 minutes. The goal is to fix the failing tests and provide a passing full regression report. Use both limits with 2 million tokens, 1 hour and 3 reminder attempts. Configure a read-only judge, show the target, execution method and budget, then wait for approval before starting and verifying the process.
```

3. Approve the budget in B. The agent checks the target, process state and heartbeat after launch. Review deliverables in A. Use the worker ID in a project management conversation to check, pause or stop supervision.

### Subagent supervision

Send this in the parent thread. Replace “Tester” with the actual name or ID. The agent verifies local history and resume support. Temporary subagents accessible only through their parent are unsupported.

```text
Use $agent-watchdog to supervise the existing subagent “Tester” until it delivers a list of failing tests with reproduction steps. Recheck every 10 minutes. Use time mode for 30 minutes with at most 2 reminder attempts. Confirm the target and budget with me first. Do not create another worker.
```

## Three budget modes

Choose a mode per worker. These defaults can be lowered before starting.

| Mode | Token limit | Elapsed time | Use case |
| --- | ---: | ---: | --- |
| Both `both` (default) | 1 billion | 24 hours | Control both usage and duration. The first limit reached stops reminders. |
| Tokens only `tokens` | 1 billion | Off | Usage is measurable and duration is hard to predict. |
| Time only `time` | Off | 24 hours | Tasks with a deadline or unreliable token counts |

**All three modes also cap reminder attempts at 20 per worker by default.** Confirm the actual limits before starting or resuming. In the first example, the third attempt exhausts the reminder budget even if only 15 minutes and 100,000 tokens have elapsed. A limit prevents new reminders. Active work can still consume tokens, so this cannot cap your bill.

The runtime counts the worker’s token increase plus observed judge usage from the first authorized start. Pauses, sleep and downtime count toward elapsed time. Restarts preserve usage. The highest usage ratio drives warnings at 50%, 80% and 95%. When crossing multiple thresholds at once, only the highest is recorded. Missing usage data blocks reminders when token limits are enabled.

## Runtime requirements and persistence

The agent checks Python 3.10+, the local Codex CLI, a running Codex daemon and readable local JSONL histories. Both worker and judge must be unarchived.

- **macOS** supports a login LaunchAgent. Once the service is verified, the management conversation can close. Keep the computer awake and the user logged in.
- **Other POSIX systems** support a foreground process. It must stay running. Closing the terminal hosting it can interrupt supervision.

## Management commands

- **Status** — “Show me the workers Watchdog is supervising and their remaining budgets.”
- **Pause** — “Pause this watch and keep its progress.”
- **Resume** — “Show remaining limits and wait for my approval before resuming.”
- **Stop** — “Stop supervision and verify that it stopped. Leave the worker alone.”
- **Remove** — “Stop this project's watches and remove Watchdog. Preserve my history and unrelated skills.”

[Background demo](docs/demo.gif) · [Operator guide](skills/agent-watchdog/references/operations.md) · [Architecture](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Release checklist](docs/releasing.md)
