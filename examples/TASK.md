# Watchdog · Task progress

Identify why empty exports fail and document the cause.

**task_started** · Attempts 1 · 2027-01-01T10:15:00+08:00

Worker `demo-export` · Turn demo-02 task_started

## Latest updates

- 10:15 Reproduced the failure on a table with no rows.

---

Read first each turn. Refresh the handoff before finishing. Free format, 1000 lines total.
<!-- watchdog:handoff -->

## Working hypothesis

The exporter may infer columns from the first row. Compare the header handling for an empty table and a one-row table before proposing a fix.
