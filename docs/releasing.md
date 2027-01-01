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
VERSION=0.1.0-beta.3
mkdir -p "dist/$VERSION"
git archive --format=zip --prefix=agent-watchdog/ -o "dist/$VERSION/agent-watchdog-$VERSION.zip" HEAD:skills/agent-watchdog
(cd "dist/$VERSION" && shasum -a 256 "agent-watchdog-$VERSION.zip" > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
```

Publish one installable ZIP and its checksum from the tagged commit. GitHub supplies the source archives. Extract the ZIP into an empty project under .agents/skills/ and compare it with the tracked skill directory. Verify the instructions, license, UI metadata, operator guide and all five Python files. Run the offline tests from the extracted package. Verify both READMEs install the entire directory from the public repository without user shell commands.
