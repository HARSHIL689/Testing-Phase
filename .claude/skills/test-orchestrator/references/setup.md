# First-time setup in a project

`scripts/setup_project.py` does this safely: it keeps existing settings, hooks and an existing `CLAUDE.md`, and only adds to them. If the user installed the kit themselves with `install.py`, all of it is done; go to step 5.

| File | Why |
|---|---|
| `.claude/hooks/testflow.py`, `prtool.py`, `autotest.py` | state, approvals, evidence, guard; pull requests; optional testing on `git push` |
| `.claude/settings.json` (merged) | records the user's approvals; blocks unapproved actions |
| `.claude/testing-guard.json` | folder name, production host patterns, standing approvals |
| `.claude/agents/test-*.md` | the three subagents |
| `CLAUDE.md` (a marked section) | explains the testing phase step by step to people and to Claude |
| `.gitignore` | keeps `testing/` out of Git, so that switching between pull requests does not disturb it |

1. Show the list and ask for a yes. Ask in the same message for hostnames of production systems (`production_patterns`).
2. Run `python ${CLAUDE_SKILL_DIR}/scripts/setup_project.py .` It prints what it did. Never add `--yes`: that option answers questions which belong to the user.
3. The setup files must be committed to the main branch, otherwise pull request branches do not contain the rules and `prtool checkout` refuses them. Tell the user the exact commands.
4. Ask the user to restart Claude Code in this project so the hooks load, then to type `/test-orchestrator` again.
5. In the new session, check that the hooks work before relying on them. Try `git commit --dry-run -m "guard check"`: the guard must block it. If it does not, tell the user the rules are not being enforced and stop.
6. If `testflow status` says the folder is not approved, run `testflow init`. Also ask once for reading the project, because every pull request needs it: `testflow gate --action read --path "**" --standing --summary "Read the project's code to test pull requests"`. Files that hold secrets stay closed anyway. The user can name fewer folders.
7. Connect GitHub and Jira: `pr-and-jira.md`, first section.

For testing by itself on `git push`, see `auto-mode.md`; for GitHub Actions, see `pr-automation.md`. Both are optional.

## What the hooks do

The guard is active only in a session that has used a testing skill, and in CI. Implementation and other phases in the same repository are not affected.

- **Approvals:** the user's typed `approve`, `reject` or `answer` line is recorded by a hook. Claude cannot write the approvals file. Pasted, quoted and code-block text is ignored.
- **Blocked without a matching gate:** edits outside the state folder, commits, pushes, installs, containers, database commands, load and security tools, deployments, Git host and Jira writes, and reading code outside the approved scope.
- **Always blocked:** production targets, merging, pushing to the main branch, force-push, deleting in Jira, `--no-verify`, `sudo`, container `prune`, opening files that hold secrets such as `.env`, and git commands that rewrite the working tree.
- **Weakened tests:** a proposed diff that changes existing test lines, adds a skip or removes assertions gets a `WARNING` that the user sees before approving.

**Limit to tell the user:** shell checks match known commands. A script that writes files or a custom deploy command can get past them. That is why every run ends with `testflow audit`, which compares every tracked and unignored file with the start of the run. Outside effects, such as a call made by a script, are not covered by the audit.

## Updating

When the skill has a newer version, compare `testflow.py` and `prtool.py` in `.claude/hooks/` with the copies in `${CLAUDE_SKILL_DIR}/scripts/`. If they differ, tell the user and offer to run `scripts/setup_project.py` again. Existing state keeps working. The update itself shows up as an unapproved change, so after the user confirms it, run `testflow start --pr <pr> --accept-changes` once. In CI the new copy takes effect once it is on the base branch.

## Without hooks

If the user declines the hooks, copy only `testflow.py`. After the user replies with a decision, record their literal words with `testflow decide "approve G-003"`. These decisions are marked `unverified`. Tell the user once that the rules are then instructions, not enforcement.
