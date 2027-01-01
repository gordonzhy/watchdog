# Watchdog

**“Should I continue?” When an agent stops halfway through a task to ask that question dozens of times a day, you’re still tied to your desk.**

Watchdog is a Codex skill that handles those routine nudges. It checks progress against the task’s acceptance criteria. If the agent has stopped and there’s still authorized work to do, Watchdog reminds it to continue in the original thread. New permissions and decisions still require human approval.

- **Automatic progress checks** run after each turn and every 10 minutes by default. Active agents work uninterrupted.
- **Shared task page** keeps the plan, progress, evidence and next steps in one local Markdown file across turns.
- **Three independent budgets** give seven ways to combine reminder rounds, token usage and elapsed time.
- **Natural language controls** let you install, start, pause and check progress from chat without typing shell commands.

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
Use $agent-watchdog to supervise thread <A_ID> at turn boundaries and every 10 minutes. The goal is to fix the failing tests and provide a passing full regression report. Set all three limits to 2 million tokens, 1 hour and 3 reminder attempts. Configure a read-only judge, show the target, execution method and budget, then wait for approval before starting and verifying the process.
```

3. Approve the budget in B. The agent checks the target, process state and heartbeat after launch. Review deliverables in A. Use the worker ID in a project management conversation to check, pause or stop supervision.

### Subagent supervision

Send this in the parent thread. Replace “Tester” with the actual name or ID. The agent verifies local history and resume support. Temporary subagents accessible only through their parent are unsupported.

```text
Use $agent-watchdog to supervise the existing subagent “Tester” until it delivers a list of failing tests with reproduction steps. Recheck every 10 minutes. Limit only elapsed time and reminders to 30 minutes and 2 attempts. Confirm the target and budget with me first. Do not create another worker.
```

## Progress and handoff

Each worker gets a private [TASK.md (example)](examples/TASK.md) at initialization. Ask the manager to “Open this task’s progress page” for a local link. The default location is `~/.agent-watchdog/<worker ID>/TASK.md`.

**Read the page before each turn and refresh it before the turn ends.** Adapt the handoff to the task. A test checklist, research findings with sources or one open debugging hypothesis can all work. Replace stale details with the current state and next step.

Watchdog syncs the turn, up to three recent updates and any native plan. When file access is unavailable, the worker can still report through progress messages and native plans. Keep human notes below the marker. Confirm scope, approvals and control requests in the conversation.

**Keep the whole page within 1,000 lines.** Aim for a short handoff and link to detailed evidence. On overflow, Watchdog first saves the exact original beside the page, then shortens the handoff and links to the archive.

The page can contain sensitive data. It stays local, survives restarts and is archived with the task on reset. Existing services need to reload the updated runtime.

## Three independent budgets, seven combinations

Enable any one, any pair or all three limits per worker. All three apply by default. Before starting or resuming, the agent lists the active caps and disabled limits for approval.

| Budget | Default cap | How it is measured |
| --- | ---: | --- |
| Reminder rounds | 20 rounds | Each delivery attempt counts, including failures, retries and uncertain results. Routine checks and the worker’s own turns do not count. |
| Tokens | 1 billion | Combined worker and judge usage |
| Elapsed time | 24 hours | Wall time from the first authorized start |

**The first enabled limit reached stops new reminders.** Active work can still consume tokens, so these limits cannot cap the bill.

- **One limit** — “Only cap reminders at 5 rounds.” Tokens and time are unrestricted.
- **Two limits** — “Only limit usage to 2 million tokens and elapsed time to 1 hour.” The 20-round cap does not apply.
- **Three limits** — “Allow up to 3 reminders, 2 million tokens and 1 hour, whichever comes first.”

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
