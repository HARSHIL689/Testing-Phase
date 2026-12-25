# State folder

Default name `testing/`. Keep it out of Git: it then stays the same while you switch between pull requests, and `prtool checkout` can work. If the team wants to share reports, copy them. Check with `git check-ignore testing testing/evidence` what is ignored already. If nothing is, offer to add it to `.gitignore`.

```
testing/
  project-profile.md      type, stack, commands, document paths, environments, tools (project-discovery)
  decisions.md            decision log (every skill)
  registry.json           functionality registry
  guides/                 test guides for this kind of project (project-discovery)
  jira.json               Jira project, status names, people, bugs (test-orchestrator, see pr-and-jira.md)
  pr-log.json             what was posted on which pull request (written by prtool)
  traceability.md         requirement -> test case -> result -> defect (test-reporting)
  defects.md              open and closed defects (test-reporting)
  plans/<pr>-analysis.md, plans/<pr>-plan.md
  cases/<functionality>.md
  drafts/<name>/...       proposed file versions, mirroring repository paths
  reports/<pr>.md         per-PR report; characters other than letters and digits become "-"
  final-test-summary.md   input to the deployment phase
  -- written only by testflow --
  state.json  approvals.json  baseline.json  gates/  diffs/  evidence/  history/
```

## Handoff from every sub-skill

Each sub-skill starts with `testflow status`, checks that its inputs exist, writes its files, and ends with a short handoff in this form:

```
Skill: unit-testing   Status: done | waiting | blocked
Files: ...   Evidence: E-0003, E-0004
Open gates: G-007
Next: ...
```

`waiting` stops the pipeline. `blocked` needs a reason and what would unblock it.

## registry.json

```json
{
  "functionalities": [
    {
      "id": "cart-total",
      "name": "Cart total",
      "requirements": ["REQ-4"],
      "files": ["src/cart.py"],
      "depends_on": ["price-discount"],
      "tests": ["tests/test_cart.py"],
      "unit_status": "passed",
      "last_tested_commit": "9f2c1ab",
      "integration": {
        "price-discount": {
          "status": "passed",
          "commits": ["9f2c1ab", "77e01cd"],
          "tests": ["tests/integration/test_cart_price.py"]
        }
      },
      "mocks": []
    }
  ]
}
```

- `depends_on`, `integration` and `mocks` use registry IDs. A dependency may be listed before it exists.
- `integration.<id>.commits` holds the `last_tested_commit` of this functionality, then of the dependency. When either moves on, `integration-due` lists the pair again.
- Statuses: `passed`, `failed`, `blocked`, `skipped`, `not_run`.
- Update the registry only from evidence on the current code.
- `unit_status` stands for the functionality's own tests. If the approved plan tests it only in another suite, such as `database`, `api` or `ui-e2e`, set it from those cases; otherwise its pairs would never become due for integration.

## decisions.md

Answers given after the profile was approved are kept here, and count over an `unknown` in the profile. project-discovery moves them into the profile the next time it is updated.

```
## D-012 (2026-01-15, PR-42, gate G-009)
Question: does the 10% discount apply before or after tax?
Decision: before tax. Decided by: <user>.
Affects: REQ-4, cases/cart-total.md
```

## Suites

`static`, `unit`, `database`, `api`, `integration`, `ui-e2e`, `regression`, `security`, `performance`, `non-functional`

If a suite needs several commands, use `testflow run --add` from the second one on; the worst outcome counts. `testflow run` ends with an error code when the suite did not pass, so chained commands stop. Run `apply`, `run` and `step` one after the other and check each result.

## How the verdict is computed

- **fail**: a selected suite failed.
- **blocked**: nothing failed, but a selected suite did not run without an approved `skip` or `accept-gap` gate, passed only on older code, has missing evidence, a pair in the registry is still due for integration, or a gate for this PR is undecided. Gates that only publish the result (commit, push, PR comment, Jira, final summary) do not count, and neither does a gate that a newer one replaces.
- `check by hand` under the verdict means a suite passed but its log shows no number of tests. Open the log before reporting it as passed.
- **pass**: everything else.
