# Changelog

## 0.1.0-beta.1 — Unreleased

First public preview candidate for local Codex supervision.

- Monitor turn boundaries, hold unchanged decisions and require separate worker and judge threads.
- Confirm combined token, elapsed time and delivery limits. Preserve state across restarts.
- Gate completion on optional Git history and named JSON checks.
- Support explicit pause, resume, stop, verified retry and archival reset.
- Include a project-local skill installer, a synthetic demo, offline tests and optional macOS background operation.

Live daemon permission inheritance, notification delivery and cross-machine behavior require environment-specific verification. See [compatibility](docs/architecture.md#compatibility).
