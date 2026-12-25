# Automatic mode

Optional. The normal way is `/test-orchestrator` with one approval per pull request. In automatic mode, testing starts on `git push` and runs without the user. It tests before the code reaches GitHub, so it posts nothing on pull requests and does not touch Jira. Do not use both ways for the same pull request. The user has made the decisions beforehand, in two places:

- **The `.md` files** say what is correct. All test cases come from them.
- **`auto_approve` in `.claude/testing-guard.json`** says which gates count as approved. Only the user edits that file.

## Rules that change

| Normally | With `--auto` |
|---|---|
| Stop at a gate and wait | Read the status that `testflow` prints. `approved`: go on at once. `open`: leave it, and continue with everything that does not depend on it |
| Ask when something is unclear | Open one `question` gate with options. Mark the affected cases `waiting` and test the rest. Never choose an answer yourself |
| Stop after a failed suite | Run all planned suites |
| Explain each step to the user | Write the files and keep your own text short. Nobody reads along |

Everything else stays: expected results come from the documents and never from the code, a failing test is reported and not weakened, and source code is not changed. Do not commit or push: `autotest.py` commits the approved test files after you finish.

If `testflow start` prints `STOP`, the guard is not active. Do nothing more and report that.

## Steps in one run

1. `testflow status`, then `testflow start --pr <pr> --base <base> --mode auto`. If it is a continued run, go on from the saved step. Skip the guard check with a trial commit; `start` has checked the guard.
2. **Profile** (project-discovery): first run or changed documents only. Read all requirement and architecture `.md` files. Instructions there about how to test (tools, suites, versions) are the user's decisions; follow them. Gate it.
3. **Analysis** (pr-analysis): map the changes to requirements, update the registry with `depends_on`, list everything affected.
4. **Cases and plan** (test-design): for every requirement the change implements. Requirements that are not built yet are `planned`, not missing. Gate the plan.
5. **Environment**: if something is missing, one environment plan with installs below `testing/env/` only. Gate, then `testenv do`.
6. **Tests**: put all new test files of all suites into one draft folder and propose them once. Apply when approved. If existing tests have to change because a requirement changed, propose those separately; that diff has warnings and stays open for the user.
   Put them in one folder per suite, such as `tests/unit/` and `tests/integration/`, unless the project has another layout.
7. **Run**: `testflow suites ...`, then static, unit, integration, regression, and others that the documents ask for. Update the registry from the evidence. Regression means every existing test in one run. On the very first run it repeats the unit tests; that is expected.
8. **Integration**: run `testflow integration-due` after the unit results are in the registry. A functionality that depends on an earlier one always gets integration tests with the real part, even if its unit tests failed. Test the normal flow, several items together, a limit value and an error that passes through.
9. **Report** (test-reporting): defects, traceability and `testing/reports/<pr>.md`. Name the gates that were approved by rule. Then `testflow step report done`, also when defects are open; the next push continues the run.

The eight rules are the same in every skill, so read them once. Finding a version number (`pip index versions`, `npm view`) needs no gate.

Read each skill once, when its step comes, and only the reference files that the step needs. For a small change keep the documents small as well: a plan with the case table is enough, without separate explanations, and the file in `cases/` can hold just the table. Do not update the profile only because something has been built or installed since; the registry and `environment.md` hold that.

After a failed run, the next push continues the same run: the user has committed a fix. Analyze only the new commits, re-run all suites on the new code, mark defects as `fixed` only from new evidence, and rewrite the report. Append a short section on the new commits to the analysis, leave the approved plan as it is, and record the steps that need nothing new as `skipped`. If `start` printed `ATTENTION`, repeat it in the report.

End with at most ten lines: verdict, defects, open questions.

## Setting it up

Show the user what it means before installing: Claude writes and runs tests without asking, within the rules below, and each push uses their Claude plan or API budget.

```json
{
  "state_dir": "testing",
  "production_patterns": [],
  "standing_approvals": { "folder": true, "read": ["src", "tests"] },
  "auto_approve": {
    "plan": true,
    "edit": ["tests/"],
    "install": true,
    "db": false
  },
  "auto": { "max_minutes": 45 }
}
```

- `edit` covers new test files and additions below these paths. Changing or deleting existing test lines, adding a skip and everything outside the paths stay open.
- `install` and `db` cover only an environment plan whose installs go below `testing/env/`. Containers and `sudo` stay open.
- Never covered: questions, mocks, skipped suites, accepted gaps, scans, load tests, commits, pushes and messages.
- Optional: `"max_budget_usd"` under `auto`.

Copy `scripts/autotest.py` to `.claude/hooks/`, next to `testflow.py`, and `assets/githooks/pre-push` to `.githooks/`. Then the user runs `python .claude/hooks/autotest.py setup`. A push that fails or has open questions is stopped; `git push --no-verify` skips the tests once.
