# Watchdog

Watchdog is a Codex skill that checks progress against your acceptance criteria and reminds an idle agent to continue when authorized work remains.

[简体中文](README.zh-CN.md) · [Prompt-only skill](skills/agent-watchdog/SKILL.md) · [Security](SECURITY.md) · [MIT](LICENSE)

## Install Watchdog

Share this repository link or release archive with an agent that can edit your project. Send this message.

```text
Install the prompt-only Watchdog skill from the repository or archive I provided. Copy only the agent-watchdog SKILL.md and LICENSE into .agents/skills/agent-watchdog/ in my current project. Do not run scripts or overwrite an existing skill. Verify the files and tell me how to invoke it.
```

## Use Watchdog

In a new project conversation, try this:

> Use $agent-watchdog to watch thread <ID> until its regression tests pass. If it stops while authorized work remains, remind it to continue. Confirm the budget with me first.

Watching another thread requires native tools to read, wait and send messages. Watchdog should explain any missing capabilities. No Python is needed for the prompt-only skill.

## Need it to keep watching after you leave?

Give Codex the repository link or full release archive with this request.

```text
Set up the full Watchdog skill in this project. Preserve existing settings. Check background support and watch thread <ID> at each turn end with a ten-minute fallback. Show me the goal, read-only judge and maximum budgets for approval before starting. Handle setup yourself and verify that the watcher is running.
```

| Capability | Prompt only | Background runtime |
| --- | --- | --- |
| Work through milestones | Yes | Yes |
| Watch another thread | While the host provides tools and keeps the supervisor active | Local Codex |
| Continue watching after the supervisor chat exits | No | Yes, while the host stays awake |
| Budgets and duplicate prevention | Limited to what the host exposes | Persistent accounting, alerts and turn tracking |
| Requirements | An agent that reads instructions | Python 3.10+, local Codex CLI and compatible session history |

The agent handles the runtime setup. macOS supports a login LaunchAgent. Other POSIX systems can run in the foreground. The judge retains recent messages and summaries. Try **1 hour, 2 million tokens and 3 attempts** first. The defaults are 24 hours, 1 billion tokens and 20 attempts. Limits prevent future reminders and cannot cap your bill or stop work in flight.

## Everyday controls

- **Status** — “Show me the workers Watchdog is supervising and their remaining budgets.”
- **Pause** — “Pause this watch and keep its progress.”
- **Resume** — “Show remaining limits and wait for my approval before resuming.”
- **Stop** — “Stop supervision and verify that it stopped. Leave the worker alone.”
- **Remove** — “Stop this project's watches and remove Watchdog. Preserve my history and unrelated skills.”

[Background demo](docs/demo.gif) · [Operator guide](skills/agent-watchdog/references/operations.md) · [Architecture](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Release checklist](docs/releasing.md)
