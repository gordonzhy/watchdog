# Watchdog

**Stop typing “continue” after every milestone.**

[简体中文](README.zh-CN.md) · [Setup and controls](skills/agent-watchdog/references/operations.md) · [Security](SECURITY.md) · [MIT](LICENSE)

Watchdog supervises a local Codex thread. When a turn ends, it asks a separate read-only session whether authorized work remains. It can send a fixed reminder, wait for a decision, or close the task. You set the limits before it starts.

**Public beta candidate · 0.1.0-beta.1.** Python 3.10+ with standard library only. POSIX foreground mode and optional macOS LaunchAgent. Live use requires a compatible local Codex CLI, daemon and JSONL history. No Windows or cloud-only support. This is an independent project.

![Simulated worker resumes once and waits for the required report](docs/demo.gif)

## Try it offline

From the extracted repository, run the demo. It simulates the judge and delivery in a temporary directory. No account, network access or model usage required.

```sh
python3 -B tools/demo.py
```

```text
Worker is running                           task_started
Work remains. Simulate one reminder         started
Judge says done. Report is missing          evidence-required
Report arrives. Both checks pass            DONE
1 simulated reminder | 0 live Codex calls
```

The worker can say “all checks passed” and the judge can agree. If you configured a test report, Watchdog still waits for the required evidence.

## Use it as a Codex skill

Link the bundled skill to one trusted project. Keep this checkout in place. The link points to your machine, so exclude it from project commits. The installer refuses to overwrite an existing skill.

```sh
python3 -B tools/skill.py install /path/to/project
```

Start a new Codex session in that project. The skill keeps its existing invocation name, **`$agent-watchdog`**.

> Use $agent-watchdog to supervise my worker until its regression tests pass. Do not publish anything. Show me the worker, judge and limits before starting. Allow at most three reminders over one hour and two million combined tokens.

The link only makes the skill available. It does not start supervision. To use without linking, follow the [CLI walkthrough](skills/agent-watchdog/references/operations.md).

## How it decides

```mermaid
flowchart LR
    A[Worker ends a turn] --> B[Check instructions and evidence]
    B --> C{Judge}
    C -->|Work remains| D[Recheck state and limits]
    D -->|Authorized| E[Queue one reminder]
    E --> F[Observe next turn]
    C -->|Blocked or stalled| G[Wait for new information]
    C -->|Complete| H[Verify configured checks]
    H -->|Passed| I[Close]
    H -->|Missing| G
```

- **Wake on turn end.** Watchdog scans appended history every two seconds and checks again after ten minutes by default.
- **Avoid duplicate reminders.** It records attempts before sending. Ambiguous delivery requires review. A new turn is evidence of activity, not proof of what triggered it.
- **Keep control.** Pause or stop supervision, review events, and inspect separate budgets per worker. An optional Git check and a [JSON report](examples/checks.json) can gate completion.
- **Know the boundary.** The judge sees recent messages and reports. It can be wrong. Watchdog cannot verify code quality independently or interrupt a worker that is already running.

## Start small

| Limit per worker | Default | Suggested first trial |
| --- | ---: | ---: |
| Combined worker and judge tokens | 1,000,000,000 | 2,000,000 |
| Elapsed time | 24 hours | 1 hour |
| Reminder attempts | 20 | 3 |

The defaults are generous. Confirm the actual limits for each worker. Limits govern future reminders. They do not cap your bill or stop in-flight work. Previews may consume model tokens outside the budget. Check [data handling and permissions](SECURITY.md) before using real transcripts.

## Stop and remove

Run from the repository root. Replace the UUID before running. Repeat for every worker. Check that `active` is false before unlinking.

```sh
TARGET='worker-uuid'
python3 -B skills/agent-watchdog/scripts/watch.py stop "$TARGET"
python3 -B skills/agent-watchdog/scripts/watch.py status "$TARGET"
python3 -B tools/skill.py uninstall /path/to/project
```

Stopping leaves private records in `~/.agent-watchdog/`. Unlinking does not cancel a queued reminder or remove stored history.

[Architecture](docs/architecture.md) · [Troubleshooting](skills/agent-watchdog/references/operations.md#troubleshooting) · [Contributing](CONTRIBUTING.md) · [Release notes](CHANGELOG.md) · [Release checklist](docs/releasing.md)
