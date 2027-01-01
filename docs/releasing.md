# Release checklist

## Preflight

- Confirm the right to publish every source file and asset. Check that the repository and bundled skill carry the same MIT notice.
- Review the exact tracked tree, all commit authors, remotes and tag contents. Exclude credentials, real UUIDs, chat histories, personal paths, local links and test output.
- Run the offline tests, demo and installer checks from a clean checkout. Verify the two README files, links and example JSON.
- On a disposable, authorized local Codex task, confirm actual judge permissions, one delivery, a new worker turn, pause, evidence gating, budget refusal and a clean stop. Verify macOS service removal separately. Record the tested versions and limitations.
- Prepare a short GitHub About description and topics. Enable private vulnerability reporting and review Actions permissions. Do not attach credentials to the offline workflow.

Suggested description: **Supervise local Codex threads with explicit budgets, evidence checks and duplicate-safe reminders.**

Suggested topics: `codex`, `agent-skills`, `developer-tools`, `automation`, `python`, `macos`.

## Cut a prerelease

Choose the actual release date and update CHANGELOG.md. Review CI results on the candidate commit. Once publication is authorized, create a tag for that commit and mark the GitHub release as a prerelease. Generate artifacts from the reviewed commit. For example, from the repository root:

```sh
VERSION=0.1.0-beta.1
mkdir -p dist
git archive --format=zip --prefix=watchdog/ -o "dist/watchdog-$VERSION.zip" HEAD
git archive --format=zip --prefix=agent-watchdog/ -o "dist/agent-watchdog-$VERSION.zip" HEAD:skills/agent-watchdog
git archive --format=zip --prefix=agent-watchdog/ -o "dist/watchdog-prompt-$VERSION.zip" HEAD:skills/agent-watchdog SKILL.md LICENSE
(cd dist && shasum -a 256 "watchdog-$VERSION.zip" "agent-watchdog-$VERSION.zip" "watchdog-prompt-$VERSION.zip" > SHA256SUMS)
```

Inspect all three ZIP files after extraction. The full standalone skill should include LICENSE, SKILL.md, UI metadata, the operator guide and all five Python files. Keep the source archive and checksums together. Publish only artifacts built from the tagged commit.

The prompt-only archive must contain just SKILL.md and LICENSE. Check it in a clean directory with no runtime files present. Keep both README files usable without shell commands.
