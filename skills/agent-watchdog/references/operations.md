# Watchdog operator guide

The agent performs setup, operation and verification. Install the complete skill directory, including this guide, agents/openai.yaml, LICENSE, SKILL.md and scripts/{watch,codex_adapter,oversight,supervision,task_board,test_watch}.py. Compare the installed files with the trusted distribution. To migrate an earlier two-file installation, preserve edits, replace the old instructions and add the matching runtime from the same revision. Never mix revisions. If a local conflict cannot be resolved safely, report it. File installation alone does not register a service.

Commands here run from the skill directory. From a repository checkout first run `cd skills/agent-watchdog`. Requires Python 3.10+ on POSIX. Background installation and desktop notifications require macOS.

Before starting, installing a service, manually restarting, resuming or retrying, show each worker’s actual limits and obtain explicit approval. Reuse exact approval for the same request. Changes require new approval. Automatic recovery with unchanged limits needs no new prompt. Preview may spend tokens outside the supervised budget.

Only GO permits a fixed reminder after fresh state, evidence and budget checks. Never forward arbitrary judge output. WAIT and STALLED hold the sample. PAUSE persists until authorized resume. DONE requires the configured evidence. CANCEL ends supervision without acceptance. Verify a new turn and actual progress after delivery.

## Before connecting

```sh
python3 --version
codex --version
codex app-server daemon version
codex exec resume --help
codex queue --help
python3 -B scripts/watch.py list
```

Verify a running local server, remote resume by UUID via `unix://`, last-message output, and queue with `--resume`. Both threads must have a single unarchived local rollout in `$CODEX_HOME/sessions/YYYY/MM/DD/` or the default `~/.codex/sessions/`. The first record must identify the thread. The reader depends on Codex internal event formats. Database-only histories are unsupported.

Use a separate idle judge dedicated to classification. With permission, open a clean directory and start `codex -s read-only -a never`. Ask it to reply only WAIT without tools. Obtain its session UUID from the host. Verify the actual restrictions and disable unrelated tools and plugins. The latest recorded turn context must show read-only, no sandbox network and approval policy never. Preflight checks cannot enforce the daemon's future behavior. If checks fail, investigate instead of loosening permissions.

## First run

Use real IDs and a measurable goal. In a trusted shell, keep sensitive data out of command history.

```sh
W=scripts/watch.py
TARGET='worker-uuid'
JUDGE='judge-uuid'
GOAL='Complete the regression suite, record evidence and stop before publishing.'
python3 -B "$W" init "$TARGET" --judge "$JUDGE" --goal "$GOAL" \
  --max-nudges 3 --max-seconds 3600 --max-tokens 2000000
python3 -B "$W" preview "$TARGET"
python3 -B "$W" run "$TARGET"
```

Only init accepts configuration options. Existing configs are never overwritten. Preview may call the judge and consumes usage independently. Run prompts for explicit approval. To use a macOS LaunchAgent choose `install` instead of `run`. Install copies scripts to the private state directory and registers a per-user job. Verify `status` after launch. Use a second terminal for controls.

## Budgets

Use `--limits` on init to select the exact subset. Omit it for all three. For batch requests use the same comma-separated string in the limits field. A dash means disabled.

| `--limits` | Token | Seconds | Reminder rounds | `--confirm-budget` |
| --- | ---: | ---: | ---: | --- |
| rounds | — | — | 20 | 0:0:20 |
| tokens | 1,000,000,000 | — | — | 1000000000:0:0 |
| time | — | 86400 | — | 0:86400:0 |
| tokens,rounds | 1,000,000,000 | — | 20 | 1000000000:0:20 |
| time,rounds | — | 86400 | 20 | 0:86400:20 |
| tokens,time | 1,000,000,000 | 86400 | — | 1000000000:86400:0 |
| tokens,time,rounds | 1,000,000,000 | 86400 | 20 | 1000000000:86400:20 |

Set positive overrides for enabled dimensions only with --max-tokens, --max-seconds and --max-nudges. Each reminder delivery attempt counts as a round, including failures and retries. Checks and worker turns are free of the round cap. The first enabled limit reached stops new reminders. Only pass --confirm-budget after explicit approval of the actual caps. Use 0 for disabled dimensions. The first-run example uses `2000000:3600:3`.

Legacy --budget-mode values tokens and time still include rounds. The legacy both value includes all three. Existing configurations retain their original caps. Use --limits for new watches. The two options are mutually exclusive.

Status, report and list refresh worker usage even during a pause. Read remaining_tokens before confirming resume or retry. A null balance is unavailable or inapplicable. If target_unknown or judge_unknown is true, do not report the last snapshot as current.

The first authorized worker process establishes its baseline. Restarts and pauses preserve cumulative usage. Sleep and downtime count toward elapsed time. Token accounting uses the worker's total_tokens increase, including cached inputs, plus the judge's observed increase during each locked call. Other activity on the same judge can distort attribution. Missing or regressing usage blocks further reminders in token modes. Monitor changes at 50%, 80% and 95% in alerts.jsonl. Crossing several levels at once reports the highest. Add --notify to init for optional macOS notifications. Limits are checked at decision points. They cannot stop active work or impose a billing limit.

## Evidence gates

At init, add `--repo /path/to/repo` to require HEAD to advance to a strict descendant of its initial commit. This does not establish authorship. Add `--report /path/to/report.json --require unit --require review` to require a trusted producer to write fresh UTF-8 JSON, at most 1 MiB, after initialization.

```json
{
  "target": "<worker UUID>",
  "commit": "<full current HEAD when --repo is enabled>",
  "checks": {"unit": true, "review": true}
}
```

Only literal true passes. Watchdog never runs commands from reports. Keep the producer independent of the worker when verification matters. Changing a report can unlock a held decision even if the worker summary stays the same. A reminder still requires positive authorization.

## Batch operation

Run `python3 -B "$W" batch "$MANIFEST"` with a private JSON array of objects using init flag names with underscores, plus target. Use an array for require and a boolean for notify. Batch initializes sequentially. Earlier configs survive a later error. Check list before retrying. Approve and start workers separately. Shared judges serialize requests and retain history. Use them only within a single trust boundary.

## Task page

Initialization creates TASK.md beside config.json. Existing watches create it on their next start with the upgraded runtime. Check board_path and board_exists in status, report or list. Reset archives it with the task. Reinstall any managed service to load updated scripts.

Read the page at the start of every turn and update it before ending the turn. Below `<!-- watchdog:handoff -->`, use a task-specific format. Keep human notes under the optional Human notes heading. The automatic area displays only available plans and up to three recent progress excerpts.

The 1000-line limit includes the automatic section and human notes. If exceeded, the next sync saves the original privately as TASK-history-*.md and links to it. The page retains both ends of a long handoff and preserves recognized human notes in full when they fit. Oversized notes are excerpted too. Review the linked original and rewrite a short, coherent handoff. An archive failure leaves the original untouched. If the marker is lost, back up the file and restore the marker. Check stderr for TASK.md update deferred.

## Controls and recovery

```sh
python3 -B "$W" status "$TARGET"
python3 -B "$W" report "$TARGET"
python3 -B "$W" pause "$TARGET"
python3 -B "$W" resume "$TARGET"
python3 -B "$W" stop "$TARGET"
```

- Pause holds supervision across restarts. Resume requires confirmation and permits a fresh decision. If inactive, start again after updating the state.
- Stop asks a foreground process to exit and unloads the managed LaunchAgent if present. Wait for active to become false. Already queued actions cannot be recalled.
- To upgrade, stop the old job, update the checkout, preview and reinstall. Check for any separate hand-written jobs. Existing legacy configs in ~/.codex-thread-watch/ remain discoverable. New state is in ~/.agent-watchdog/ under the worker UUID.
- Use reset only after an explicit request and a verified stop. It moves the task directory into a private archive. Do not use reset to bypass a limit.
- Report shows status and the last 20 entries from each audit stream. Private audit files can contain identifiers. Do not post them publicly.

## Troubleshooting

| Status or symptom | Next check |
| --- | --- |
| judge-unsafe or judge-busy | Check the judge's actual permissions and most recent completed turn. The lock waits up to 30 seconds. |
| tokens-unknown or judge-usage-unknown | Check status again after the usage event arrives. The watcher reconciles attributable late counts on the next check. A replaced log, an intervening turn before the usage event or a legacy unknown without a checkpoint requires manual review. Never clear the flag or reset spent amounts. |
| WAIT, STALLED, repeated-report | Inspect remaining work and update evidence. Use resume only when there is new information or explicit authorization. |
| evidence-required | Check target, modification time, test names, boolean values and full HEAD. |
| queued-unconfirmed or queue-unknown | Check the real queue, lock ownership and worker history. Do not resend on a guess. |
| active with stale heartbeat | Check the process and logs. Heartbeats normally update every 15 seconds and can pause during calls. Stale means over 300 seconds. |
| No end event | Check for an interrupted task, changed file, incomplete line or records beyond the 16 MiB tail. Running workers are never force-killed. |

If you have verified non-delivery and the user authorizes retry, stop first. Run `python3 -B "$W" retry "$TARGET" --verified-undelivered`, confirm limits and restart. This releases the current turn for re-evaluation without resetting attempts.
