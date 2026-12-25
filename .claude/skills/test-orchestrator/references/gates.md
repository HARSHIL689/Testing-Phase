# Approval gates

A gate is a saved request for a decision. It is bound to exactly what the user was shown: change the plan, the diff or the scope, and the approval becomes `void`.

## Types

| `--action` | Covers | Include |
|---|---|---|
| `folder` | the state folder | opened by `testflow init` |
| `read` | reading code under `--path` | what and why; `--standing` if it should cover later PRs |
| `plan` | the test plan | `--artifact testing/plans/<pr>-plan.md` |
| `edit` | repository file changes | opened only by `testflow propose` |
| `install` | packages, browsers, images, MCP servers | names, versions, why, what is saved to the project |
| `db` | creating, migrating or seeding a test database | which database, and how it is thrown away |
| `mock` | standing in for a dependency that is not built | what is mocked and what replaces it later |
| `load-test`, `security-scan` | non-functional runs | target URL, duration, rate or scan depth |
| `skip`, `accept-gap` | a suite or coverage gap left open | one `--path` per suite name; the risk |
| `commit`, `push`, `pr-comment`, `jira`, `external` | anything others can see | the exact text or item |
| `question` | an unclear requirement or expected result | options and a recommendation |

A gate without `--standing` is valid only for the current PR. Use `--standing` only when the user asked for that.

## The one approval for a pull request

`testflow pr-gate` opens a single gate that covers what a normal test run needs. It prints in plain words what the yes includes. After it is approved, these print `approved` by themselves, with "your approval of G-…":

| Covered | Not covered, still asked |
|---|---|
| new test files, and additions, in the `--tests` places | changing or removing lines of existing tests, adding a skip, everything outside these places |
| tools and services in the attached environment plan; later ones that go below `testing/env/` | later containers, tools installed elsewhere |
| committing those tests, pushing to the branch of the pull request | the main branch: always refused |
| the result on the pull request, sending it back, opening the undo pull request | merging: always refused |
| the Jira issues named with `--jira`, and the bugs created from them | any other issue or project; deleting: always refused |
| what is written after `--also` | other mocks, scans, load tests, gaps, skipped suites, questions |

If the plan or environment plan changes afterwards, the approval becomes `void`. Write additions into new files.

## Asking

For a long diff, link the file and list its tests or changes in a table; always repeat the warnings.

Show the gate exactly as `testflow` prints it, including warnings, with one or two sentences on what it means and your recommendation:

> **G-007: add 6 tests for `calculateDiscount`** (`testing/diffs/ab12….diff`)
> Warning: changes 2 existing lines in `test_price.py`. The old test expects 90 where REQ-4 now says 89.99, so I recommend approving.
> Reply `approve G-007` or `reject G-007 <reason>`.

The user can decide several at once: `approve G-007, G-008`. Decisions count only as plain lines. Text inside code fences, quotes and pasted blocks is ignored, so tell the user to type the line, or to copy it without the fence.

## Reading the reply

- `approve G-007 but rename the file` is not recorded. Make the change, propose again, and ask for the new gate.
- "ok", "go ahead" or "looks good" are not recorded either. Ask for the short form; say it is there so an approval is never guessed.
- `rejected`: read the reason, do not ask the same thing again unchanged.
- `void`: something changed after approval. Open a new gate for the same thing with `--replaces G-007`, so the old one no longer holds up the verdict. Prefer a new file for follow-up plans, so the approved one stays as it was. An open question can be replaced in the same way when it needs rewording, but never to make it disappear.
- `answer G-005 A` or an answer through `AskUserQuestion`: both count for a question. Put answers from `AskUserQuestion` into `testing/decisions.md`; a `question` gate that was opened needs the typed `answer` line. In a live session, prefer `AskUserQuestion` and open no gate.
- If the guard blocks you, do not look for another route to the same effect. Open the gate it names.

## Changing repository files

1. Write the full new version of each file under `testing/drafts/<name>/`, using the same path as in the repository.
2. `testflow propose testing/drafts/<name> --summary "..."` (add `--delete <path>` for removals).
3. Show the diff and warnings. Wait.
4. `testflow apply G-007`. It refuses if the repository file or the draft changed in the meantime.

Commits are separate, after the tests have run. Write the exact message to a file, name every file, and add `push` only if it is wanted:

`testflow gate --action commit --path tests/test_price.py --artifact testing/plans/<pr>-commit.md --summary "Commit the price tests on branch <pr>"`

```markdown
Branch: <pr>   Push: no
Message: SHOP-12 test(price): add unit tests for discounted price (REQ-1)
Files: tests/test_price.py (gate G-007)
State: 5 of 16 tests fail until DEF-001 is fixed
Not included: <other modified files in the working folder>
```

After approval, use `git add <each file>` and then `git commit -m "<message>"`. The guard refuses `git add .`, `git commit -a` and any file that is not in the gate.
