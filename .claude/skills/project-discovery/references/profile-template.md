# Profile template

Keep the headings: other testing skills look them up by name. Remove rows that cannot apply, and write `unknown` rather than leaving a cell empty. Sources: `doc`, `manifest`, `name`, `user`.

```markdown
# Project profile
Updated: <date>. Whether it is confirmed is shown by `testflow status`, not here.

## Summary
<What the product does and for whom, two sentences.>

## Components
| Component | Path | Type | Language and framework | Source |
|---|---|---|---|---|
| web | `web/` | web | TypeScript, React | manifest |

## Suites
| Suite | Applies | Reason | Command | Source |
|---|---|---|---|---|
| static | yes | ESLint configured | `npm run lint` | manifest |
| unit | yes | | `npm test` | manifest |
| database | no | no database | | user |
| api | | | | |
| integration | | | | |
| ui-e2e | | | | |
| regression | yes | always, from the second functionality on | | |
| security | | per PR / milestone | | |
| performance | | per PR / milestone | | |
| non-functional | | per PR / milestone | | |

## Test tools
| Purpose | Tool | Present | Source |
|---|---|---|---|
| coverage | | yes / missing | |

## Environments
| Name | Address or how to start it | Used for | Production? | Source |
|---|---|---|---|---|

Test data: <synthetic, how it is made>. Test accounts: <where they are kept, never the values>.

## Targets
| Target | Value | Source |
|---|---|---|
| Line and branch coverage of changed code | 100% | user |
| Response time, users, error rate, browsers, devices, security standard | | |

## Documents
Requirements: `docs/requirement.md`. Architecture: `docs/architecture.md` (contracts: section ..., states: ..., roles: ..., test mapping: ...). Test guides used: ...

## Integrations
Git host: ... Jira: project key or `not used`. CI: ... Mode: interactive | PR automation | both.

## Requirements index
| ID | Requirement in short | Where | Acceptance criteria | Testable | Question |
|---|---|---|---|---|---|
| REQ-1 | Prices round half up | `docs/requirements.md:4` | yes | yes | |
| T-REQ-2 | Large orders get a discount | `docs/requirements.md:9` | none | no | G-004 |

`T-` marks an ID given by the testing phase because the document has none.

## Contradictions and open questions
| What | Source A | Source B | Gate or decision |
|---|---|---|---|

## Fingerprints
| File | Hash |
|---|---|
| `docs/requirements.md` | 0123456789ab |
```

List a manifest the user did not let you read under Contradictions and open questions, with its path in backticks. `discover check` then knows about it.
