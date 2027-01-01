# Watchdog · Task progress

## Goal and acceptance criteria

Fix exports of empty tables and supply a passing regression report.

- Worker `demo-export`
- Last watch status **task_started**
- Latest worker turn demo-02 task_started
- Reminder attempts 1
- Page updated 2027-01-01T10:15:00+08:00

## Execution plan · 2/3

10:00

- [x] Reproduce the export failure
- [x] Fix empty table handling
- [ ] **In progress** Run the full suite and deliver the report

## Recent worker updates

- 10:15 42 regression tests passed. Eight are still running.
- 10:10 All eight export tests passed after the fix.
- 10:05 Reproduced the failure on an empty table.

---

Watchdog updates the section above. Edit the handoff below.
<!-- watchdog:handoff -->

## Handoff

- Next step — Wait for the eight outstanding tests, verify the count and attach the report.
- Evidence — Fixed empty table handling. All eight export tests passed in `reports/export.xml`.
- Blockers — None. Acceptance is pending the full regression result.

## Human notes

Preserve existing column names and order. Highlight the empty table case in the report.
