# Changelog

## 0.1.0-beta.6 — 2027-01-01

- Make handoffs free-form and request a read and refresh every turn. Show a plan only when present and keep the latest three progress excerpts.
- Enforce a 1000-line page on sync. Archive the original locally before shortening oversized content.

## 0.1.0-beta.5 — 2027-01-01

- Create a private TASK.md per worker. Track plans and progress during active turns.
- Preserve handoffs and human notes across checks and restarts. Include the page path in authorized reminders.
- Expose board_path and board_exists in status, report and list. Archive the page on reset.

## 0.1.0-beta.4 — 2027-01-01

- Combine any nonempty subset of reminder rounds, tokens and elapsed time with --limits. The first enabled cap reached stops new reminders.
- Keep all three defaults for unspecified budgets and preserve existing configurations and legacy confirmations.
- Report enabled limits and remaining rounds. Ignore disabled dimensions in warnings and retries.

## 0.1.0-beta.3 — 2027-01-01

- Reconcile delayed judge usage once when it can be attributed to the original call. Unverifiable usage still blocks reminders.
- Refresh worker usage during pauses and check the remaining token budget before resume or retry.

## 0.1.0-beta.2 — 2027-01-01

- Ship one complete skill. The agent manages setup and controls through chat. The local runtime handles every ongoing watch.
- Replace older two-file installations with the complete skill directory. Preserve settings and local edits.
- Document eligible workers, the three budget modes and platform limits. The runtime code is unchanged.

## 0.1.0-beta.1 — 2027-01-01

First public preview for local Codex supervision.

- Install the standalone Markdown skill from the repository or release archive. Background supervision is opt-in.
- Monitor turn boundaries, hold unchanged decisions and require separate worker and judge threads.
- Confirm combined token, elapsed time and delivery limits. Preserve state across restarts.
- Gate completion on optional Git history and named JSON checks.
- Support explicit pause, resume, stop, verified retry and archival reset.
- Include an optional developer helper, a synthetic demo, offline tests and optional macOS background operation.

Live daemon permission inheritance, notification delivery and cross-machine behavior require environment-specific verification. See [compatibility](docs/architecture.md#compatibility).
