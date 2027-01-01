# Contributing to Watchdog

Small pull requests with a reproducible case are welcome. Start with the [architecture](docs/architecture.md) and [operator guide](skills/agent-watchdog/references/operations.md). For sensitive reports see [SECURITY.md](SECURITY.md).

Use Python 3.10 or newer on a POSIX host. Run these commands from the repository root.

```sh
python3 -B skills/agent-watchdog/scripts/test_watch.py
python3 -B tools/demo.py
```

Tests should use synthetic transcripts, temporary homes and simulated delivery. Never send real reminders in CI. Keep Codex-specific details inside the adapter. Changes to budgets, pause, authorization or retries should include a negative test showing when the worker must stay idle. Keep README examples in English and Chinese aligned.

Check that a fresh install refuses an unrelated skill at the same path. Do not commit local links, credentials, real logs or generated state. Describe observed results and any untested platforms. Contributions are accepted under the [MIT license](LICENSE).
