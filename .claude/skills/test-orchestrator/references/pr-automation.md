# PR automation (GitHub Actions)

Optional: tests start by themselves when a pull request is opened, and people decide by comment. The test job has no access to Jira and cannot send a pull request back; after the run, `/test-orchestrator <n>` in a normal session publishes the result.

For other Git hosts, keep the same design and ask before writing the pipeline.

## How a run works

1. A PR is opened or updated, or an authorized reviewer comments `/testing ...`.
2. `prepare`: a trusted step takes the guard and skills from the **base branch**, restores the saved state, and rebuilds approvals from PR comments by people with write access.
3. `test`: Claude continues from the saved step with read-only repository permissions. At a gate it runs `testflow step <name> waiting` and stops.
4. `report`: a separate job without Claude posts the open gates and report.
5. `commit`: when a reviewer has approved a diff plus commit and push, a separate job without Claude commits exactly that diff. Files under `.github/` and `.claude/` are left for a person.

Replies on the PR:

```
/testing approve G-007 3f9a1c22b0
/testing reject G-007 the discount is applied before tax
/testing answer G-009 round half up
```

The code after the gate ID ties the approval to what was displayed. Silence never counts.

## Behavior in CI

- `AskUserQuestion` is not available. Use `question` gates.
- Collect every question you can reach before stopping, because each round costs a run and a person's attention.
- The checkout is fresh. For gates that are approved, run `testflow apply` again before executing tests.
- `testing/` from an earlier run is restored except approvals, which come only from comments.

## Setting it up

Do this only after the interactive setup works. Ask for, and show as a diff:

1. Reviewers allowed to approve (`TESTING_APPROVERS`, a repository variable; empty means anyone with write access).
2. Standing approvals in `.claude/testing-guard.json`. CI needs at least `"folder": true`; `"read"` paths avoid asking on every PR. Explain that these apply to every later run.
3. Limits: `--max-turns`, `timeout-minutes`.
4. The `ANTHROPIC_API_KEY` repository secret. The user adds it; never ask for its value.
5. Packages the test commands need, as normal setup steps in the workflow.

Then merge the setup to the default branch. Comment triggers use the workflow on the default branch, and the guard comes from the base branch, so it has no effect until merged.

## Security

- **Forks do not run.** Their code would execute next to the API key. A maintainer can test such a PR interactively.
- The test job runs PR code, so anyone who can push a branch can run code beside that key. Use a dedicated key with a spending limit, and give the job no other secrets.
- Do not switch the trigger to `pull_request_target`.
- Protect the base branch, `.claude/` and `.github/` with required reviews. They hold the rules.
- A push made with the workflow's own token does not start another workflow. After the commit job, a reviewer can comment `/testing continue` to re-run on the new commit.
