# Security and privacy

Watchdog can send another instruction to an existing worker. That worker retains its existing access. Limit supervision to trusted tasks you own or have explicit authorization to operate. Keep manual approval for irreversible actions. Test with a disposable task before unattended use.

The managing agent operates the local runtime. Installing the skill copies files. Starting a watch requires a separate authorization for the worker, judge and budget. Review the source before granting access.

## Runtime data flow

- The local watcher reads Codex JSONL history, optional Git metadata and optional check reports. It sends the goal, recent user or forwarded messages, worker summaries and check outcomes to a dedicated judge through Codex. That content can reach the configured model provider and remain in session history.
- The read-only preflight checks recorded sandbox settings. It cannot enforce tool restrictions at the provider or daemon. Read-only does not imply confidentiality. Use a dedicated environment, no unrelated tools and no cross-tenant sharing.
- TASK.md, TASK-history-*.md archives and board.json can contain sensitive goals, plan steps and assistant excerpts. Filtering is best effort. Keep both local. Notes cannot grant permissions or establish acceptance. The watcher does not forward this page to the judge. Workers opening it may expose its contents to their configured provider.
- Logs, settings, confirmations and state live in the user's home directory. Alerts may appear on the lock screen. Do not publish local configs, real identifiers, logs, model transcripts or screenshots containing them.
- Anyone able to modify your local checkout, agent runtime, state files or evidence producer can influence decisions. Review changes before upgrading. The worker can still make mistakes. Usage counters are estimates, not payment controls.

## Containment and reports

Pause or stop the supervisor, verify worker activity and check outstanding queue entries separately. Stop the worker yourself if needed. Revoke exposed credentials through their issuer. Preserve only sanitized evidence for diagnosis.

Use the repository's **Security → Report a vulnerability** option when available. Otherwise ask the maintainer for a private contact channel without posting technical details. Do not open a public issue containing a suspected vulnerability, live IDs, credentials or logs. Include the affected revision, environment, impact and a minimal synthetic reproduction in private.
